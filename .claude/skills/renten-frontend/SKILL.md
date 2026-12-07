---
name: renten-frontend
description: Use when building or changing templates, pages, htmx partials, CSS, theming, translations (Bangla/English) or the /manage/ dashboard UI in the Renten car_rental repo.
---

# Renten frontend, pages and i18n

Server-rendered Django templates with Tailwind v4 and htmx (ADR-003). Source:
`docs/system-design.md` → "পেজ অনুযায়ী স্পেসিফিকেশন" and "API, frontend ও
theming"; mockups in `docs/ui-design/` (see its README for the screen → page
map and design tokens).

## Before building a page

1. Find the page in the spec tables (A public site, B customer account,
   C `/manage/`, D platform) for its URL, contents, htmx behaviour and use
   case ID.
2. Open the matching mockup in `docs/ui-design/` for layout and copy.
3. The view calls services only; templates get plain data.

## Rules

- **htmx.** A request with the `HX-Request` header returns a partial from
  `partials/` (via `django-htmx`); otherwise the full page. Filters push the
  URL. Pending payment results poll with `hx-trigger="every 3s"`.
- **No-JS works.** Booking must complete without JavaScript (progressive
  enhancement). Alpine.js only for small interactions.
- **Components.** Cards, buttons and fields live in one place
  (`{% include %}` or `django-cotton`); never copy-paste markup.
- **Theming.** CSS uses semantic tokens (`--accent`, `--hero`, …). Each
  tenant's `BrandSettings` overrides them in one `<style>` block in
  `base.html`, so every tenant shares one compiled CSS file. Accent colours
  must reach 4.5:1 contrast. Support dark and light mode.
- **i18n.** Every URL is under `i18n_patterns` (`/en/`, `/bn/`); the tenant
  picks the default. UI strings use gettext (`.po`); tenant content uses
  `wagtail-localize` and `django-modeltranslation` (`name_bn`, `name_en`).
  Money is shown in taka with lakh grouping; the default timezone is
  Asia/Dhaka.
- **Accessibility (WCAG 2.2 AA).** Real `<button>`, `<a href>`, and `<label>`
  with every input; booking works fully by keyboard; visible focus; touch
  targets ≥ 44 px; text contrast ≥ 4.5:1.
- **Performance.** Public pages p95 < 800 ms (TTFB < 200 ms), htmx partials <
  200 ms; the home page is usable on 3G in 3 s.
- **`/manage/`** uses the same tokens. Pickup and return checks take photos
  straight from the camera (`<input capture>`).
- **Content.** Use `[PLACEHOLDER]` values, never invented prices or contact
  details.

## Customer site

- `renten.rental.storefront`: booking pages (search, car list, later car
  page and checkout) as plain views under `i18n_patterns` (`/bn/`, `/en/`).
- `renten.rental.cms` (Wagtail): editor content. `HomePage` is a
  StreamField of fixed-design blocks in `cms/blocks.py`; a block that shows
  live data reads it through services in `get_context`. Editors use
  `/cms/`. New strings: `makemessages -l bn` (ignore `.venv`), fill
  `locale/bn/LC_MESSAGES/django.po`, `compilemessages`, commit both files.

## Tailwind build

`assets/css/renten.css` is the source: tokens as CSS variables in `:root`
(light and dark), mapped into the Tailwind theme with `@theme inline`
(`bg-panel`, `text-muted`, `border-line`, `text-accent-ink`, …), plus a few
shared component classes (`btn`, `panel`, `badge`, `field-input`).
`scripts/build_css.sh` downloads the pinned standalone CLI (checksum
verified) and writes `static/css/renten.css`, which is git-ignored; CI builds
it too. Only `renten/` is scanned, so a class built in Python must be written
out in full (see `STATUS_BADGES` in `manage_tags.py`).

## Design tokens (from the mockups)

Inter for body text and Space Grotesk for headings; ink `#0E1116`, page
`#F6F7F9`, border `#E3E7EC`, muted `#5B6470`, accent `#FF6A3D`, link/hover
`#C2410C`.
