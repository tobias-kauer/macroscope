# Raspberry Pi exhibition application

This project renders a provisional reconstruction of the supplied TouchDesigner network controlled by a rotary encoder. A stable launcher, installed separately from the app, tries Git once per boot, then starts the locally installed version. An update is accepted after it has opened the display and GPIO and drawn frames for five seconds. A candidate that fails this check is discarded and the previous release is launched. This check cannot detect every defect: verify changes on the actual hardware before an exhibition. On power loss during a download the old release remains selected. One update may take ten seconds before offline startup.

## Test the app on your Mac

The Mac automatically uses keyboard simulation and opens a window. In **Terminal on the Mac**, run:

```sh
cd '/Users/tobi/Documents/Uni/TONGJI/STUDIO Communciationdesign/raspberry-installation'
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Press **Up** to increase and **Down** to decrease the value. Press **Space** to simulate the encoder button and restart the app with the value reset. Press **Escape** or close the window to exit. For fullscreen, run `python main.py --fullscreen`. Run `deactivate` when finished. GPIO packages and hardware are not needed on the Mac. On other computers, `python main.py --simulate` explicitly enables the same keyboard mode. Raspberry Pi service runs normally with GPIO.

## Stromatolites effect and tuning

`effect.py` renders a **provisional approximation** of the expanded TouchDesigner network. The export identifies `null4` as the displayed TOP and the path through `lookup1`, `lookup2`, composite, threshold, blur, displacement and multiple noise nodes. The saved project container also refers to `./out1`, which is absent from the export, so the intended final display is not completely certain. `encoder` is a Keyboard In CHOP feeding a looping Count CHOP with maximum 20; this app maps clockwise/counterclockwise to increasing/decreasing that 0–20 count. The physical button restarts the app, as before. On Mac use Up/Down and Space.

There is no reference image and TouchDesigner built-in noise algorithms, implicit defaults, colour lookup and blending behavior are not fully specified in the expanded files. The reconstruction uses deterministic interpolated noise, a five-colour substitute palette and contrast stretching; it **is not verified to look identical**. The source has no explicit time expression on the visible path, so it recomputes when the count changes rather than inventing animation. Rendering runs on a background worker and discards obsolete results when turning quickly. Response time and thermal behavior need measurement on the Pi.

Edit `effect.json` on the Mac and press **R** in the app to reload; press **D** to show input, count, configuration path and errors. `render.resolution` (128–1536, default 800) and `render.max_octaves` (1–10, default 5) trade quality for render time; `seed`, `encoder_min`, `encoder_max`, `period_floor`, `palette`, and `reconstruction` contrast percentiles are adjustable. The `nodes` section records parameters found in the export. Numeric `period`, `harmon`, `spread`, `gain`, `exp`, `amp`, `offset`, `seed` for noise nodes, brightness/gamma/contrast/invert/blacklevel for level nodes, threshold/soften, blur size, and displacement weights are used where the approximation implements that node. Expression strings, TouchDesigner flags, colour blend modes, and other recorded values are references only and are not evaluated. Some original nodes and connections are simplified; modifying an unsupported field will not change the picture. `max_octaves` caps node harmonics for performance. The five RGB palette entries and contrast stretch are reconstruction choices rather than recovered TouchDesigner values.

On the Pi, the release's `effect.json` is the default. For durable local tuning, copy it to `~/exhibition/effect.json` (for example `cp ~/exhibition/releases/$(cat ~/exhibition/state/current)/effect.json ~/exhibition/effect.json`), edit that file and press R. It takes precedence over release defaults and is not overwritten by Git updates. `EXHIBITION_EFFECT_CONFIG` can select another file. Invalid JSON or render settings are reported in debug and the journal; the last valid config remains active when reload fails. Back up local tuning before replacing it. To compare faithfully, provide a reference render/recording from the original project and the complete node settings, including defaults.

## Debugging the effect

Press **D** to show or hide the diagnostic overlay, or launch `python main.py --debug` on the Mac. The overlay shows loop FPS (not render throughput or a GPU benchmark), input source, encoder value, display and canvas size, and the calibration file path. Press Tab to open calibration. On Raspberry Pi, view errors with `journalctl --user -u exhibition.service -f`. The overlay reports the encoder count and the active effect configuration; error details are also written to the terminal or journal.

## Projection and output calibration

The app draws its content onto a square canvas sized to the display, from 640 to 1920 pixels by default. `output.py` is a separate layer that masks the canvas to a circle and maps it to a four-corner quadrilateral on the display. The area outside the mapped image is black. The circle is enabled by default. On a projector, black still emits some light depending on the projector's black level and ambient lighting.

Connect a keyboard to the Pi for calibration, or use the same controls in the Mac simulator. Put the projector in its final position, display the app fullscreen on the intended output, and press **Tab** (or **F1**, or Fn + F1 on some keyboards). A circle, crosshair and four corner handles appear. The orange outline is the square surrounding the circle, not the circle's edge.

| Key | Action in calibration |
| --- | --- |
| Mouse | Drag a corner handle |
| `1`–`4` | Select a corner, clockwise from top left |
| Arrow keys | Move the selected corner one display pixel |
| Shift + arrow | Move it ten pixels |
| `C` | Toggle circular masking on or off |
| `[` / `]` | Decrease or increase the circle radius |
| `Enter` or `F2` | Save the current calibration |
| `F3` | Restore defaults in memory; press F2 to save them |
| `Tab`, `F1` or Escape | Close calibration and continue running |

If function keys do not reach the Pi app, use **Tab** with the app focused. If no keyboard shortcut reaches it, from your Mac run `ssh macroscope@macroscope.local 'mkdir -p ~/.config/exhibition && touch ~/.config/exhibition/open-calibration'`. The running app opens calibration within a second; connect a mouse to the Pi to drag handles and press Enter to save. This request works after the updated app has been installed and started. If you use a terminal on the graphical desktop to start it manually, `python main.py --calibrate` opens calibration immediately.

Move the corners until the projected ring aligns with the physical circle; adjust radius for a small safety margin. The corners can correct perspective, skew, scale, position and rotation. Corner moves are constrained to the screen and to convex shapes. If your projector is too oblique, physically reposition it first. This is a planar perspective warp: it does not correct lens distortion, curved surfaces or arbitrary nonlinear deformation. The warp uses bilinear interpolation. Details beyond the canvas resolution cannot be recovered by enlarging the image. Calibrate again if the display resolution, aspect ratio or projector position changes.

Press **Enter** after adjusting. Settings are stored in `~/.config/exhibition/output.json` on the machine being used, independently of application releases and Git updates. Mac and Pi have separate settings. Exiting calibration without saving keeps changes only until the app restarts. To reset permanently, use F3 then F2, or delete the settings file while the app is stopped. A keyboard is needed to change these settings; ordinary encoder operation needs no keyboard.

To replace the demo later, render your own content onto `output.scene` (a Pygame surface), and call `output.present()` after drawing. Continue passing events to `output.handle(event)` before app keyboard shortcuts so calibration takes priority. Use `output.scene.get_size()` for the canvas dimensions and position important content inside the circle; the output layer handles masking and mapping. Call `output.present()` when your content changes, or `output.present(scene_changed=False)` for unchanged frames to avoid unnecessary processing. The app skips the transform while idle. Rendering cost and frame rate depend on display resolution and Pi hardware. To trade detail for speed, set `EXHIBITION_SCENE_SIZE` to a square canvas size between 320 and 4096 before launching. Recalibrate and evaluate image quality and performance on the projector.

### If you installed an earlier version

This release uses NumPy, OpenCV and `output.py`. On the **Mac**, install the requirements in the app's virtual environment as shown above and commit and push the new project files. On the **Pi**, install NumPy and OpenCV and transfer the updated requirements and supervisor before requesting an update:

```sh
sudo apt update
sudo apt install -y python3-numpy python3-opencv
cp ~/exhibition/requirements.txt ~/exhibition/requirements.txt.backup
cp ~/exhibition/supervisor.py ~/exhibition/supervisor.py.backup
```

From the **Mac**, copy the updated files to the Pi:

```sh
scp '/Users/tobi/Documents/Uni/TONGJI/STUDIO Communciationdesign/raspberry-installation/requirements.txt' macroscope@macroscope.local:~/exhibition/requirements.txt
scp '/Users/tobi/Documents/Uni/TONGJI/STUDIO Communciationdesign/raspberry-installation/supervisor.py' macroscope@macroscope.local:~/exhibition/supervisor.py
```

Then use the remote update commands in Part G. Before changing dependencies or the supervisor, preserve a copy of the existing `~/exhibition/requirements.txt` and `~/exhibition/supervisor.py` so you can restore them if needed. The old release can continue to run with these packages installed. On a fresh install, follow Parts A–F normally.

## A. Install Raspberry Pi OS — on the Mac

1. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and insert the microSD card. Select Raspberry Pi 4 and **Raspberry Pi OS (64-bit) with desktop**, not Lite. This guide targets the current Raspberry Pi OS desktop with labwc/Wayland. Labels may change with Imager versions.
2. Select the card; it will be erased. In OS customisation set hostname `macroscope`, username `macroscope` and a strong password, your Wi-Fi SSID and password, wireless country **CN**, timezone **Asia/Shanghai**, and keyboard layout. Enable SSH with password authentication or your public key. Save and write the card.
3. Insert the card into the Pi, connect HDMI, network and power. Desktop autologin is the default on Raspberry Pi OS desktop; if needed, on the Pi use `sudo raspi-config`, System Options → Boot / Auto Login → Desktop Autologin. Wait for the first boot. Do not connect GPIO while powered.

[Official Imager instructions](https://www.raspberrypi.com/documentation/computers/imager.html) and [Raspberry Pi getting started](https://www.raspberrypi.com/documentation/computers/getting-started.html) explain these options.

## B. Connect from the Mac

Your Pi username and hostname are both `macroscope`. Both devices must be on the same network, without client isolation:

```sh
ssh macroscope@macroscope.local
```

Accept the host key only after verifying its fingerprint on the Pi if possible, then enter the password. If `.local` fails, find the Pi's address in your router's connected-device list or run `hostname -I` on the Pi with a keyboard and monitor; then use `ssh macroscope@IP_ADDRESS`. Some public and campus networks isolate devices.

To enable key login, on the **Mac**:

```sh
ssh-keygen -t ed25519
ssh-copy-id macroscope@macroscope.local
```

If `ssh-copy-id` is unavailable, use `cat ~/.ssh/id_ed25519.pub | ssh macroscope@macroscope.local 'umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys'`. Keep your private key private. To copy this project from the **Mac**, use this path on your Mac:

```sh
scp -r '/Users/tobi/Documents/Uni/TONGJI/STUDIO Communciationdesign/raspberry-installation' macroscope@macroscope.local:~/raspberry-installation
```

On the **Pi**, switch Wi-Fi with `nmcli device wifi list` then `nmcli device wifi connect 'NETWORK_NAME' password 'NETWORK_PASSWORD'`. Changing the network may disconnect SSH. Use `nmcli device status`, `ip addr`, and `systemctl status ssh` for diagnosis; check power, credentials, country setting, router isolation and address. NetworkManager connection commands can expose the password in shell history; clear that entry or use `nmcli --ask device wifi connect 'NETWORK_NAME'` interactively.

## C. Install software — on the Pi

Internet access to Raspberry Pi/Debian package repositories is needed for this initial step. If unavailable, use an accessible network or preinstall the matching packages from trusted media; copying application files alone does not install system dependencies.

```sh
sudo apt update
sudo apt full-upgrade -y
sudo apt install -y git python3-venv python3-pygame python3-numpy python3-opencv python3-gpiozero python3-lgpio python3-pip
sudo usermod -aG gpio "$USER"
sudo reboot
```

Reconnect after reboot. The installer creates a virtual environment with `--system-site-packages`, using OS packages; it does not use pip at startup. The `gpio` group controls access to GPIO devices. Log out and back in after a group change. Check `groups` and `ls -l /dev/gpiochip*`. Raspberry Pi OS package availability may differ between releases; check `apt policy python3-lgpio` if installation fails.

## D. Create a GitHub repository — on the Mac

Create an empty repository on GitHub, without a README or license. In Terminal:

```sh
cd '/Users/tobi/Documents/Uni/TONGJI/STUDIO Communciationdesign/raspberry-installation'
git init -b main
git add .
git commit -m 'Initial exhibition app'
git remote add origin https://github.com/YOUR_ACCOUNT/YOUR_REPOSITORY.git
git push -u origin main
```

GitHub may ask you to authenticate using its supported login methods. The Pi only needs read access. On the **Pi**, if reachable, `git clone https://github.com/YOUR_ACCOUNT/YOUR_REPOSITORY.git ~/raspberry-installation`; alternatively use SCP above. Do not clone over a directory that already exists. In `~/exhibition/config.json` after installation, replace the placeholder URL and change `branch` only if necessary. Keep `config.json` on the Pi private to that installation: updates do not overwrite it. Verify access with:

```sh
timeout 10s env GIT_TERMINAL_PROMPT=0 git ls-remote https://github.com/YOUR_ACCOUNT/YOUR_REPOSITORY.git refs/heads/main
```

For a private repo, create a dedicated key on the **Pi** with `ssh-keygen -t ed25519 -f ~/.ssh/exhibition_deploy -N ''`, and add the contents of `~/.ssh/exhibition_deploy.pub` to the repository's Settings → Deploy keys as **read-only**. Configure `~/.ssh/config` with `Host github.com`, `HostName github.com`, `User git`, `IdentityFile ~/.ssh/exhibition_deploy`, and `IdentitiesOnly yes` on separate indented lines. Verify GitHub's host fingerprint against [GitHub's published fingerprints](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/githubs-ssh-key-fingerprints) before accepting it interactively. Set the URL to `git@github.com:YOUR_ACCOUNT/YOUR_REPOSITORY.git`, then run `git ls-remote` interactively once. The launcher uses batch mode and never accepts an unknown host key or prompts. Protect the Pi and its unencrypted deploy key; revoke the key if lost. [GitHub deploy key documentation](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys).

## E. Wire and test

**Disconnect power before wiring.** The physical header has two rows, with pin 1 at the 3.3 V end; use `pinout` on the Pi for a diagram. Numbers below are BCM, not physical numbering:

| Encoder | BCM | Physical pin |
|---|---:|---:|
| CLK / A | GPIO17 | 11 |
| DT / B | GPIO27 | 13 |
| SW | GPIO22 | 15 |
| Ground | — | 6 |
| VCC, if required | 3.3 V | 1 |

```text
Pi pin 11 GPIO17 ─── CLK / A
Pi pin 13 GPIO27 ─── DT  / B
Pi pin 15 GPIO22 ─── SW
Pi pin  6 GND    ─── GND / common
Pi pin  1 3.3 V  ─── VCC (only if module requires power)
```

For a bare mechanical encoder, connect the rotation switch common to ground, the A and B contacts to GPIO17 and GPIO27, and the two button contacts between GPIO22 and ground. GPIO Zero enables internal pull-ups. Determine contacts from the encoder's datasheet or a multimeter; pin ordering varies. For a five-pin module connect CLK, DT, SW and GND as above and VCC to **3.3 V** if its circuit requires it. Inspect its schematic: its outputs must be open switches to ground or 3.3 V compatible. Never feed 5 V to a GPIO pin. No external pull-ups are needed for a bare switch; module pull-ups must also connect only to 3.3 V. If direction is reversed, exchange CLK and DT with power off. Adjust GPIO and debounce in `~/exhibition/config.json`.

After installing as below, test on the **Pi** (stop the app first):

```sh
systemctl --user stop exhibition.service
EXHIBITION_CONFIG="$HOME/exhibition/config.json" ~/exhibition/venv/bin/python ~/exhibition/releases/initial/encoder_test.py
```

Turn both ways and press the button; Ctrl-C exits. Mechanical encoders differ in detents and bounce; tune `debounce_seconds` if steps are missed or repeated. For a manual fullscreen run, use a terminal **inside the Pi desktop**:

```sh
EXHIBITION_CONFIG="$HOME/exhibition/config.json" ~/exhibition/venv/bin/python ~/exhibition/releases/initial/main.py
```

Escape exits. The encoder button exits the app with restart code 75; the supervisor starts a clean new process when running under the service.

## F. Install autostart — on the Pi

```sh
cd ~/raspberry-installation
./install.sh
nano ~/exhibition/config.json
sudo raspi-config
```

In `raspi-config` disable Display Options → Screen Blanking, and confirm desktop autologin. Reboot with `sudo reboot`. The graphical desktop starts the user service using the session's display environment. The app uses fullscreen Pygame and hides the cursor; the desktop may briefly appear during startup. Disable any separately installed screen saver or sleep manager as well. See [Raspberry Pi display configuration](https://www.raspberrypi.com/documentation/computers/configuration.html). After reboot use `systemctl --user status exhibition.service` and `journalctl --user -u exhibition.service -b` to check it. If another session manager does not run desktop autostart entries, select Raspberry Pi OS's default desktop.

Make system logs persistent and limited on the **Pi**:

```sh
sudo mkdir -p /etc/systemd/journald.conf.d
printf '[Journal]\nStorage=persistent\nSystemMaxUse=100M\n' | sudo tee /etc/systemd/journald.conf.d/exhibition.conf
sudo systemctl restart systemd-journald
```

The supervisor also rotates `~/exhibition/state/exhibition.log` at 1 MiB with three backups. Application exceptions go to the system journal.

## G. Everyday updates

On the **Mac**, edit app files, then:

```sh
git add .
git commit -m 'Update exhibition'
git push
```

On next Pi reboot, the launcher clones `main` to a temporary directory with a ten-second total Git timeout and batch authentication. It checks Python syntax and dependency file, launches the candidate and waits for its health signal. If it fails or cannot be reached the existing release runs. This is a startup check, not a guarantee that later behavior is correct. The launcher and installation system are intentionally separate and are not updated automatically. Review and reinstall those files manually when needed.

To trigger one update without reboot, on the **Pi over SSH**:

```sh
systemctl --user stop exhibition.service
rm -f "/run/user/$(id -u)/exhibition-update-attempted"
systemctl --user reset-failed exhibition.service
systemctl --user start exhibition.service
```

When dependencies change, install the needed packages on the Pi first, then update `~/exhibition/requirements.txt` to exactly match the new repository file. The launcher rejects releases with different requirements until you do so. Install system packages with apt, or install explicitly into `~/exhibition/venv` using pip and pinned versions. Prepare packages in advance for offline use. Updating dependencies can affect the previous release too; verify compatibility and preserve a working environment before changing them.

## China and offline transfer

GitHub connectivity in mainland China varies by ISP, location and time. HTTPS and SSH may work but either may be slow or fail; do not rely on one as a guaranteed fallback. [Independent connectivity observations](https://www.whatworksinchina.com/apps/github/) report intermittent failures. Test the actual repo. On the **Pi**:

```sh
getent ahosts github.com
curl -I --connect-timeout 4 --max-time 10 https://github.com
timeout 10s env GIT_TERMINAL_PROMPT=0 git ls-remote https://github.com/YOUR_ACCOUNT/YOUR_REPOSITORY.git refs/heads/main
```

`curl` may need `sudo apt install curl`. Check DNS with `resolvectl status`; retry later or use a local network mirror. Do not disable TLS certificate verification. A trusted local mirror can be configured as the repository URL, but keep it synchronised and access controlled.

For initial setup without GitHub, copy this folder by SCP or USB and follow the package and installation steps. To manually install an updated application, copy the whole folder via SCP to `~/incoming-exhibition` or copy it from a mounted USB drive, then on the **Pi**:

```sh
systemctl --user stop exhibition.service
release="manual-$(date +%Y%m%d-%H%M%S)"
mkdir ~/exhibition/releases/"$release"
cp ~/incoming-exhibition/{main.py,encoder.py,config.py,output.py,effect.py,effect.json,encoder_test.py,requirements.txt} ~/exhibition/releases/"$release"/
~/exhibition/venv/bin/python -m py_compile ~/exhibition/releases/"$release"/{main,encoder,config,output,effect}.py
cp ~/exhibition/state/current ~/exhibition/state/previous
printf '%s\n' "$release" > ~/exhibition/state/current
systemctl --user reset-failed exhibition.service
systemctl --user start exhibition.service
```

Check dependencies and test the manual release before exhibition use. For repeated transfers use a new release directory name each time so the previous release is preserved. Manual copies do not get the automatic candidate health check. The next successful Git update may replace them. For USB, use the desktop file manager to mount the drive and copy the project to `~/incoming-exhibition`, then run the same commands. Never unplug storage during a write.

## Maintenance — on the Pi

```sh
systemctl --user status exhibition.service
journalctl --user -u exhibition.service -f
tail -f ~/exhibition/state/exhibition.log
systemctl --user restart exhibition.service
systemctl --user stop exhibition.service
systemctl --user start exhibition.service
cat ~/exhibition/state/current
```

Escape stops the app intentionally until manually started or next login. To disable automatic start, run `mv ~/.config/autostart/exhibition.desktop ~/.config/autostart/exhibition.desktop.disabled` and stop the service. To re-enable, reverse that `mv` and start the service. Manual rollback:

```sh
systemctl --user stop exhibition.service
cat ~/exhibition/state/previous
cp ~/exhibition/state/previous ~/exhibition/state/current
systemctl --user reset-failed exhibition.service
systemctl --user start exhibition.service
```

Rollback persists until the next update attempt, which can reintroduce the same revision; fix or revert it on GitHub. Crashes restart with a delay, limited to four starts in 120 seconds; `systemctl --user reset-failed exhibition.service` clears the limit. A missing graphical session, GPIO permissions, invalid config, or broken installed dependencies can prevent both versions starting. Inspect the journal. Release folders accumulate; remove old unused directories only after confirming current and previous pointers.

## Acceptance checklist

Perform on the actual Pi: first boot and autologin; internet boot; Wi-Fi off; Wi-Fi on with GitHub unavailable; 10-second timeout; valid update; interrupted download; syntax error update; early startup crash and rollback; later crash and rate limit; both encoder directions; button resets state without network; Escape stops; power interruption recovery. Check logs and current/previous pointers after each. Also leave the display unattended to confirm it does not blank. Physical timing, electrical compatibility and compositor behavior depend on your hardware and OS and must be checked there.
