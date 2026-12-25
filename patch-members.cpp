#include "dcp/container.h"

#include <cstddef>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <utility>
#include <vector>

using x32::dcp::Container;
using x32::dcp::Member;

struct Replacement {
    std::string path;
    std::vector<std::uint8_t> bytes;
    std::size_t entry_offset;
    std::size_t block_start;
    std::size_t block_end;
};

int main(int argc, char** argv) {
    if (argc < 5 || argc % 2 != 1) {
        std::cerr << "usage: patch-members original.update candidate.update "
                     "member/path replacement-file [member/path replacement-file ...]\n";
        return 2;
    }
    Container original;
    std::string error;
    if (!original.load(argv[1], &error) || !original.verify_header(&error) ||
        !original.verify_members()) {
        std::cerr << "original package validation failed: " << error << "\n";
        return 1;
    }
    Container edited;
    if (!edited.load(argv[1], &error)) {
        std::cerr << "reload failed: " << error << "\n";
        return 1;
    }
    std::vector<Replacement> changes;
    for (int arg = 3; arg < argc; arg += 2) {
        const std::string path = argv[arg];
        for (const auto& change : changes) {
            if (change.path == path) {
                std::cerr << "duplicate target: " << path << "\n";
                return 1;
            }
        }
        Member* target = nullptr;
        for (const auto& member : edited.members()) {
            if (member.path == path) {
                target = const_cast<Member*>(&member);
                break;
            }
        }
        if (!target) {
            std::cerr << "member not found: " << path << "\n";
            return 1;
        }
        std::ifstream input(argv[arg + 1], std::ios::binary);
        if (!input) {
            std::cerr << "cannot open replacement: " << argv[arg + 1] << "\n";
            return 1;
        }
        std::vector<std::uint8_t> bytes{std::istreambuf_iterator<char>(input),
                                        std::istreambuf_iterator<char>()};
        if (bytes.size() != target->size) {
            std::cerr << "replacement length mismatch: " << path << "\n";
            return 1;
        }
        const std::size_t block_start = static_cast<std::size_t>(target->block) * 512;
        const std::size_t block_end = block_start + ((target->size + 511) / 512) * 512;
        changes.push_back({path, std::move(bytes), target->entry_offset,
                           block_start, block_end});
        edited.encrypt_member(*target, changes.back().bytes);
    }
    edited.reseal();
    if (!edited.save(argv[2], &error)) {
        std::cerr << "save failed: " << error << "\n";
        return 1;
    }

    Container candidate;
    if (!candidate.load(argv[2], &error) || !candidate.verify_header(&error) ||
        !candidate.verify_members()) {
        std::cerr << "candidate package validation failed: " << error << "\n";
        return 1;
    }
    if (candidate.members().size() != original.members().size()) {
        std::cerr << "member count changed\n";
        return 1;
    }
    std::size_t unchanged = 0;
    for (std::size_t i = 0; i < original.members().size(); ++i) {
        const auto& before = original.members()[i];
        const auto& after = candidate.members()[i];
        if (before.path != after.path || before.block != after.block ||
            before.size != after.size) {
            std::cerr << "member metadata changed at " << i << "\n";
            return 1;
        }
        const auto content = candidate.decrypt_member(after);
        bool modified = false;
        for (const auto& change : changes) {
            if (before.path == change.path) {
                modified = true;
                if (content != change.bytes) {
                    std::cerr << "replacement readback differs: " << before.path << "\n";
                    return 1;
                }
                break;
            }
        }
        if (!modified) {
            if (content != original.decrypt_member(before)) {
                std::cerr << "unrelated member changed: " << before.path << "\n";
                return 1;
            }
            ++unchanged;
        }
    }
    const auto& before = original.raw();
    const auto& after = candidate.raw();
    if (before.size() != after.size()) {
        std::cerr << "package length changed\n";
        return 1;
    }
    std::size_t changed_bytes = 0;
    for (std::size_t i = 0; i < before.size(); ++i) {
        if (before[i] == after[i]) continue;
        bool allowed = i >= 96 && i < 128;
        for (const auto& change : changes) {
            if ((i >= change.entry_offset + 96 && i < change.entry_offset + 128) ||
                (i >= change.block_start && i < change.block_end)) {
                allowed = true;
                break;
            }
        }
        if (!allowed) {
            std::cerr << "unexpected package byte change at offset " << i << "\n";
            return 1;
        }
        ++changed_bytes;
    }
    std::cout << "header OK; members " << candidate.members().size() << "/"
              << candidate.members().size() << " OK\n"
              << "replacements verified: " << changes.size() << "\n"
              << "unrelated member plaintext unchanged: " << unchanged << "/"
              << unchanged << "\n"
              << "package bytes changed only in target blocks/checksums: "
              << changed_bytes << "\n";
}
