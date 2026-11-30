# Renten UI design (customer journey)

Static mockups of the redesigned customer-facing site, exported from the
"Car Rental — UI/UX Redesign" design canvas
(https://claude.ai/artifact/DwxfaYNUTo8vfkaLRgaWoR) on 2026-11-30.

They are a visual reference for templates, not production code. Each
`.dc.html` file needs the canvas runtime (`./support.js`), so it does not
render on its own. Open the canvas link to see them working.

| File | Screen | System design page |
| --- | --- | --- |
| `Main.dc.html` | Home: hero search, steps, popular fleet, blog, CTA | A. Home `/` |
| `Cars.dc.html` | Car list: trip bar, filters, sort, results, pagination | A. Car list `/cars/` |
| `CarDetail.dc.html` | Car detail: gallery, specs, policy, price summary | A. Car detail `/cars/<slug>/` |
| `Booking.dc.html` | Checkout: extras, driver details, payment, hold timer | A. Checkout `/cars/<slug>/book/` |
| `Confirmation.dc.html` | Booking confirmed | A. Confirmation `/booking/<ref>/` |
| `Dashboard.dc.html` | My bookings: upcoming / past / cancelled | B. `/account/bookings/` |
| `Login.dc.html` | Sign in / sign up | A. `/account/login/` |
| `MobileHome.dc.html` | Home at phone width (390 × 844) | A. Home `/` |

`canvas.json` is the canvas index (screen sizes and order).

Design tokens used across the screens: Inter (body) and Space Grotesk
(headings); ink `#0E1116`, page `#F6F7F9`, border `#E3E7EC`, muted text
`#5B6470`, accent `#FF6A3D` (hover/link `#C2410C`). Prices and contact
details are `[PLACEHOLDER]` values to be filled from real data.
