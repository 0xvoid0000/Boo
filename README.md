<div align="center">
  <img src="docs/boo.gif" width="864" alt="Boo chases a mint spark and peeks over the letters BOO">
  <p><strong>A little ghost who lives on your Windows desktop.</strong></p>
  <p>
    <a href="https://github.com/0xvoid0000/Boo/releases/latest/download/Boo.exe"><img src="https://img.shields.io/badge/Download_Boo-Windows_x64-FF9D52?style=for-the-badge" alt="Download Boo.exe for Windows x64"></a>
    <a href="https://github.com/0xvoid0000/Boo/releases/latest"><img src="https://img.shields.io/github/v/release/0xvoid0000/Boo?style=for-the-badge&color=70E6B5" alt="Latest release"></a>
    <a href="https://github.com/0xvoid0000/Boo/releases"><img src="https://img.shields.io/github/downloads/0xvoid0000/Boo/total?style=for-the-badge&color=BCA7EE" alt="Release downloads"></a>
  </p>
</div>

Boo likes sitting on windows, chasing the cursor and falling asleep in inconvenient places. Close the window he's sleeping on and he wakes up as he falls.

He can also carry files between apps and open your favourite shortcuts.

## Getting started

Download [**Boo.exe**](https://github.com/0xvoid0000/Boo/releases/latest/download/Boo.exe) from [Releases](https://github.com/0xvoid0000/Boo/releases) and run it on Windows x64. Give it a few seconds to unpack. Look for the orange ghost in the system tray. Right-click the icon for settings, tricks or **Quit**.

If you're running from source, see [Build and run](BUILD.md).

## Two ways to put him to work

| Quick launch | File carrier |
| :---: | :---: |
| ![A ring of six shortcuts and a parcel](docs/quick-launch.png) | ![Boo waiting with three files](docs/file-carrier.png) |
| Double-click Boo. Click a shortcut to open it, or right-click to pin an app, file or folder. | Drop files on Boo, switch to another app and drag the numbered parcel into it. Take too long and he gets impatient. |

The carrier offers a copy. Cancel a drag and he keeps holding the parcel. He remembers paths until delivery, clearing or exit. Keep the originals in place until you're done.

## Getting to know him

![Boo winking, playing dead, yawning, sneezing and chasing a spark](docs/reactions.png)

| Try this | What happens |
| --- | --- |
| Stroke the top of his head with the pointer | He closes his eyes and leans in. |
| Pick him up by one corner | He hangs from that spot and tries to wriggle free. |
| Shake him back and forth | He gets dizzy. |
| Flick and release | He sulks. A really hard throw might get you a dramatic flop and a one-eyed peek. |
| Throw him twice in quick succession | He might dodge you next time. Pet him to make up. |
| Leave him alone | He explores, naps or comes over to get your attention. |

Use **Show a trick** in the tray to see a sneeze, wink, stretch or ember chase. Some actions are unavailable while he sleeps, carries files or recovers from a throw.

<details>
<summary>Watch Boo chase one of his own sparks</summary>

![Boo chasing an ember](docs/ember.gif)

</details>

## Make him yours

Open **Customize** in the tray to change his eye colour, glow, opacity or frame rate. Try 30 FPS on battery. **Restore defaults** brings back the original look. You can also turn off automatic naps, disable grabbing or limit where he sits inside apps.

## What stays on your PC

Boo runs offline. He uses window bounds, the system caret and Windows UI Automation to find places to sit. He checks narrow strips of screen pixels for visible edges and discards them. Some apps hide their controls, so he may only see their window frames.

Shortcuts, preferences, trust, petting count and favourite screen areas are saved locally in Windows settings under `DesktopSprite/Ghost`. You don't need an account.

[Build and test](BUILD.md) · [Third-party notices](notices/)
