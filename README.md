# X32 Compact 4.15 stock screen lab

**Update test** · The [4.13 to 4.15 comparison](UPDATE-TEST.md) covers the stock application's USB installer, SD readback, preset recall and backup restoration in QEMU. The separate physical DCP startup loader remains untested.

This documents an offline test for a use case where the X32 Compact's USB port must remain free for recording and backups, while the organization logo stays on the built-in boot and lock screens. No vendor firmware, artwork, SD image, or update package is distributed here.

## Findings from firmware 4.15

Using the [nanocodium X32 emulator](https://github.com/nanocodium/x32-emulator) at commit `b4cbafadcb2f98dcad7a076f989d5cfdfb3143b1` to decrypt a user-supplied 4.15 update:

| Screen | Stock update member and format |
| --- | --- |
| Compact boot | `logo/X32C.bmp`, 617 × 225, uncompressed 8-bit BMP V4, 64 palette entries, 139,878 bytes |
| Built-in lock fallback | `styles/ablesque.rsrc.z`, resource 107, variant 0, 311 × 222 indexed raw pixels |

The fallback image is drawn when the application cannot open `CustomLock.bmp` from USB. The default 4.15 lock screen appeared in the emulator with no USB drive after holding the HOME surface button for about five seconds. For the internal fallback, limit artwork to palette indices 0–63: a 256-index test rendered incorrectly, while the 64-index version rendered cleanly. This is distinct from the documented USB `CustomLock.bmp` palette requirement.

The resource bundle is a 16-byte header, raw DEFLATE stream, and 8-byte gzip CRC/size trailer. The header has resource count 1,461. Resource 107 has three variants; only the 69,042 pixel bytes in variant 0 need replacement. `patch_lock_resource.py` keeps the bundle's byte length and header exactly the same, fills compression slack with empty DEFLATE blocks, and checks CRC and full decompression.

## Reproduce offline

Use your own legally obtained 4.15 `.update` and the pinned emulator source. Its `x32emu extract` command produces the plaintext members. Make the boot replacement from the extracted `logo/X32C.bmp` template, preserving its exact length, dimensions, header, and 64-entry palette. Prepare a 311 × 222 indexed lock image using the required palette reference and indices 0–63.

In the emulator source tree, compile the member replacer against its container library:

```sh
g++ -std=c++20 -O2 -Isrc /path/to/patch-members.cpp \
    src/dcp/container.cpp src/dcp/md5.cpp src/dcp/rolling_cipher.cpp \
    -o patch-members
```

Build the replacement lock resource, then change only the two update members:

```sh
python3 patch_lock_resource.py extracted/styles/ablesque.rsrc.z \
    lock-311x222-indexed.png palette-reference-CustomLock.bmp \
    replacement-ablesque.rsrc.z

./patch-members original.update candidate.update \
    logo/X32C.bmp replacement-X32C.bmp \
    styles/ablesque.rsrc.z replacement-ablesque.rsrc.z

x32emu verify candidate.update
x32emu mk-sd candidate.update candidate-sd.img
```

The replacer verifies the original and candidate package checksums, the exact replacement readback, all unrelated member plaintext, and that package byte differences stay within the two encrypted member blocks and required checksum fields.

In one local test, the package had `197/197` valid members and `195/195` unrelated plaintext members identical to the original. The modified Compact boot image appeared in the emulator, firmware 4.15 reached its welcome screen, and a HOME hold showed the modified built-in lock image with no USB drive. A second run using the **unmodified original application** and a copy of the customized virtual SD still showed both images. That isolates the runtime images to the virtual corefs/SD data. The emulator creates its own boot handoff; it does not validate whether the physical mixer's original DCP loader will accept a modified package or whether a hardware update will preserve presets. Nothing was flashed in this test.

Thanks to the nanocodium emulator project and OpenMixerProject for the groundwork that made this test possible. This lab is an independent user case, prepared with AI assistance. It does not include vendor binaries or keys.
