# Salati desktop UI research and redesign blueprint

## Research sources

- [Microsoft Windows UI overview](https://learn.microsoft.com/en-us/windows/apps/develop/user-interface)
- [Microsoft Fluent 2 layout](https://fluent2.microsoft.design/layout)
- [Windows app settings guidelines](https://learn.microsoft.com/en-us/windows/apps/design/app-settings/guidelines-for-app-settings)
- [Windows navigation basics](https://learn.microsoft.com/en-us/windows/uwp/design/basics/navigation-basics)
- [Material 3 desktop guidance](https://m3.material.io/foundations/desktop)

## What good desktop UI has in common

1. **One clear information hierarchy.** The current prayer, next prayer, and today's schedule are the primary content. Settings are a full page with a constrained readable width, not a second dashboard hidden beside the first one.
2. **A real grid.** Use a fixed spacing scale, aligned labels and controls, equal column widths, predictable margins, and one max content width. Avoid controls stretched to the full monitor width.
3. **Settings cards with purpose.** Each row has a title, short description, and one control aligned consistently. Section headers group related rows; nested expanders are reserved for genuinely advanced options.
4. **Strong state communication.** Current prayer, next prayer, loading, saved, error, location permission, and unsaved changes need distinct visual states. Color is supplementary; text and icons must still communicate the state.
5. **Desktop interaction conventions.** Keyboard focus, hover/pressed states, predictable tab order, standard controls, and a single obvious primary action matter more than decorative effects.
6. **Responsive density.** A wide window should show more useful information in a denser two-column grid; a narrow window should collapse to one column without changing the order or meaning of the content.

## What is currently weak in Salati

- The Tkinter UI mixes geometry managers, ad-hoc colors, duplicated translation updates, and repeated card construction in one large `main.py`.
- The home screen and settings screen do not share a clear component system or spacing scale.
- Settings have too many visually equal sections, so location, time adjustments, notification behavior, and appearance compete for attention.
- The current visual language uses large colored surfaces and borders where spacing and alignment should provide hierarchy.
- Several old calculation-method constants and translation labels remain after the app moved to one fixed calculation profile.
- The app has no explicit design tokens for spacing, radii, control heights, typography, focus, or semantic states.
- The app has useful behavior tests, but no layout-level assertions for alignment, responsive breakpoints, or state transitions.

## Target structure

### Home

- Compact title bar with brand, location, connection/status, and Settings command.
- Primary hero: **Current prayer** when adhan was within 30 minutes, with elapsed time; otherwise **Next prayer** with remaining time.
- Schedule table with six aligned rows: Fajr, Sunrise, Dhuhr, Asr, Maghrib, Isha.
- One highlighted row for the active/next prayer; no competing panels.

### Settings

- Full-window settings page with a back command and a content column capped around 1000–1100 px.
- Section order: **Location**, **Prayer time adjustments**, **Notifications**, **Appearance**, **Background behavior**, **Updates**.
- Flat settings rows with icon, title, description, and right-aligned control.
- One primary `Save & refresh` command in a sticky bottom command area; clear saved/unsaved status.
- Automatic location is the primary action; manual country/city remains directly below it.
- No calculation-method selector. The fixed profile is stated once, and offsets are the adjustment mechanism.

## Visual direction

- Blue-first Windows desktop palette: deep navy base, blue accent, cyan/teal secondary accent, warm amber for warnings and active time indicators.
- Use one surface elevation treatment, not a different border and background for every group.
- Use 8 px spacing units, 12–16 px control heights/padding, consistent 12 px section gaps, and 24 px page margins.
- Use Segoe UI typography with three levels only: page title, section title, body/label.
- Use icons as semantic anchors, not decoration. Every icon has a text label or accessible tooltip.
- Keep effects restrained: subtle hover/focus transitions, no excessive gradients, shadows, or animated panels.

## Refactor acceptance criteria

- No mixed `pack`/`grid` ownership in the same parent.
- No dead calculation-method UI or unused method-selection code.
- No hard-coded layout dimensions that prevent resizing.
- One source of truth for theme tokens, spacing, typography, and translations.
- Home and settings render through reusable components.
- Existing calculation, location, offset, alert, language, and taskbar tests remain green.
- Add tests for active-prayer state, elapsed-time text, fixed method behavior, and all six displayed time rows.
