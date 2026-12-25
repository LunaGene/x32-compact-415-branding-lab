# Stock 4.13 application update test on a virtual X32 Compact

The stock 4.13 application installed a stock 4.15 package and a customized 4.15 package on separate copies of one virtual SD. In both runs the application reported “Update completed, rebooting...”. The only content changes were the Compact boot image and the default X32 lock image documented in [the project notes](README.md).

This test ran the application's Setup → Global → Update FW function. The original DCP startup loader was absent. The emulator supplied the initial boot configuration and a new process started the installed application after the update. This is the distinction between the two paths in [Behringer's instructions on pages 6 and 7](https://cdn-media.empowertribe.com/db0a5872548943aa91fb0a8d474ed8b6/Behringer_X32_Firmware_V4.13_2024-04-15.pdf#page=6).

## Reproduction notes

1. Use [nanocodium's emulator at b4cbafa](https://github.com/nanocodium/x32-emulator/tree/b4cbafadcb2f98dcad7a076f989d5cfdfb3143b1), its patched QEMU 10.0.0, and your own 4.13 update. Build the initial 128 MiB virtual card with `mk-sd`. Use `MDL=X32C` in the configuration. Use writable image files on the host, keeping each trial separate. Avoid snapshot mode for this test.
2. In 4.13, save two channel presets, an FX preset, a routing preset and a scene. Set distinct channel names, EQ, gate, dynamics, FX parameters, routing, fader and pan. Use Shutdown and wait for the safe switch-off message. Verify recall after cold start on one copy. Clone the same saved card for the two update runs.
3. Use separate 64 MiB FAT32 USB images, each with one 4.15 package under its original release filename. After boot, attach each as USB mass storage on `usb-bus.1`. Use Setup → Global → Update FW, choose the file and accept the console backup. Capture the file check, write, firmware integrity check and completion screens. Wait for completion before ending the guest.
4. Use the MBR to locate the firmware partition on a stopped copy. In this emulation it began at byte 6,291,456. Both installations wrote the complete 7,851,008-byte update verbatim at that location. The next 13,312 bytes repeated data from 65,536 bytes before the package end in both cases. Limit file comparisons to the declared package length. The firmware partition differs from a synthetic `mk-sd` image.
5. Verify the installed bytes using the emulator and start the read-back application via `mk-elf` with a copy of its corresponding updated SD and USB disconnected. Do not rebuild the card. Check serial, the firmware version, stored names and actual recall. Run a separate restore on clean 4.15 cards if testing the backup.

## Results

- The virtual cards' third and fourth partitions were byte-identical to the saved 4.13 baseline immediately after installation. Both USB backups contained 147 matching files.
- A newly saved 4.15 channel preset survived another cold start and loaded onto a different channel in both runs. Both exported 148 matching files after the new save.
- Both installed copies reported 4.15 and restored 26 starting values without a backup import. Changing parameters and recalling five saved entries produced 48 matching readbacks per run. Both also passed restore on separate clean cards. A subsequent comparison of 728 OSC responses matched across the two 4.15 guests.
- The built-in logos reappeared after unplugging USB override media. A factory reset on an additional disposable customized 4.15 card cleared a test preset and left both graphics intact.
- For a separate synthetic tone comparison the Compact model required virtual input 9 for channel 1 and Main L/R mapped to virtual outputs 15/16 for the emulator's WAV tap. Two aligned 100 ms windows matched sample for sample. In separate USB recording trials without DSP co-simulation, both guests wrote a WAV header with no sample data.

These results concern virtual cards with test data. Physical loader behavior, real recorder audio, board-specific hardware and real show data remain unverified. No vendor binaries, test card images or personal artwork are included.
