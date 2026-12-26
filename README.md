# Miqat

Miqat is a calm, lightweight Windows prayer companion for local prayer times, prayer alerts, Adhan sounds, Iqamah reminders, Dhikr reminders, and an optional taskbar countdown.

![Miqat brand mark](Miqat-brand-mark.png)

## Features

- Location search with type-to-filter country and city selection
- Multiple Aladhan calculation profiles, including MWL, Umm al-Qura, Karachi, ISNA, Egypt, Tehran, Gulf Region, Kuwait, Qatar, Singapore, and Turkey
- Fajr, Sunrise, Dhuhr, Asr, Maghrib, and Isha schedule
- Optional reminder before prayer and alert at prayer time
- Adhan/notification sound selection and volume control
- Iqamah and Dhikr reminders
- Arabic and English interface with multiple themes
- Background operation and optional Windows startup
- Windows installer and GitHub release updates

## Install

Run this in PowerShell to install the latest published Windows release:

```powershell
irm https://raw.githubusercontent.com/MakaVeli2202/Miqat/main/install.ps1 | iex
```

To install a specific release:

```powershell
& ([scriptblock]::Create((irm https://raw.githubusercontent.com/MakaVeli2202/Miqat/main/install.ps1))) -Version v1.5.1
```

The installer is per-user and does not require administrator privileges. Releases are published on the [GitHub Releases page](https://github.com/MakaVeli2202/Miqat/releases).

## Run from source

Windows and Python 3.15 x64 are recommended.

```powershell
py -3.15 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe main.py
```

Run the test suite with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

## Build a Windows release

Install [Inno Setup](https://jrsoftware.org/isinfo.php), then run:

```powershell
.\.venv\Scripts\python.exe build_release.py --tag v1.5.1 --repo MakaVeli2202/Miqat --iscc ISCC.exe
```

GitHub Actions builds and attaches `Miqat-Setup.exe`, `Miqat-Windows.zip`, and `Miqat-Source.zip` to a draft when the Windows build workflow is manually dispatched from main for an existing stable tag. Review the upgrade check and all three uploaded sizes and SHA-256 digests before approving publication.

## Data and privacy

Prayer times are requested from the [AlAdhan Prayer Times API](https://aladhan.com/prayer-times-api) using the selected location and calculation profile. Preferences are stored locally under `%LOCALAPPDATA%\PrayerDesk`.

## Contributing

Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request. Bug reports and feature requests belong in [GitHub Issues](https://github.com/MakaVeli2202/Miqat/issues).

## License and assets

The source code is licensed under [MIT](LICENSE). Third-party artwork, fonts, audio, and location data retain their respective licenses; see `build/notices` before redistribution.

## Prayer calculations and offline use

Miqat stores preferences at `%LOCALAPPDATA%/PrayerDesk/settings.json`. The updated fields are described in [settings.schema.json](settings.schema.json). Existing display, notification and iqamah settings continue to work.

- Regional selection is automatic by default. Choose a city in Miqat, or set `coordinates` to an object with numeric `latitude` and `longitude`. Set `calculation_auto` to false to use the manual profile, school and latitude adjustment. Regional profiles are suggestions based on supported countries and the nearest city in Miqat's offline directory.
- `school` accepts 0 (Standard) and 1 (Hanafi). `latitudeAdjustmentMethod` accepts 1 (middle of the night), 2 (one seventh) and 3 (angle based). `tune` applies API offsets in the order Imsak, Fajr, Sunrise, Dhuhr, Asr, Maghrib, Sunset, Isha, Midnight. Miqat's existing prayer offsets are applied separately.
- Miqat downloads the current and next month, then keeps each `cache_YYYY_MM.json` in a location and profile folder under `PrayerDesk/calendars`. Cached prayer times work offline. A new location, changed profile or missing month requires a successful download. The API's IANA timezone is used with the bundled timezone data.
- `prayer_reminders` sets minutes per prayer. Use null to inherit the existing reminder and 0 to disable the advance reminder. `prayer_audio` accepts default, mute, chime or athan for each prayer. To play a full Athan, select athan and set `full_adhan_file` to a local WAV you have permission to use. Without that file the existing short Athan clip is used.
- Keep Miqat running in the tray for scheduled reminders and audio. On installed Windows builds, `windows_toasts` enables native toasts alongside the banner. Windows notification settings can suppress delivery.
- The compact card uses an available taskbar slot beside the notification area. A taskbar without a verified gap uses the tray icon without a floating card.
