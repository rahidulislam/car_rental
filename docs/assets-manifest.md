# Assets manifest

Every placeholder image on the customer site. All of them are AI-generated
for now (owner decision, 2026-12-12) and will be replaced with real photos
over time. To replace one, keep the path and file name (or pick a photo in
`/cms/` where the block has a Photo field), then set Status to `replaced`.

Generated with Figma AI (model `gpt-image-2.5-flare`) in the Figma file
"Renten hero images"; prompts asked for no logos, no readable text, no real
people and no faces. Car photos show generic cars "in the style of" the
category, not a specific make's branding.

| ID | Path | Used on | Size / ratio | Source | Prompt (short) | Credit | Alt text | Status |
|---|---|---|---|---|---|---|---|---|
| IMG-001 | static/img/home/hero-city.webp | Home slideshow, slide 1 | 1536×864, 16:9 | ai | White sedan on a Dhaka avenue at golden hour | none | decorative (slide text carries meaning) | placeholder |
| IMG-002 | static/img/home/hero-tea.webp | Home slideshow, slide 2 | 1536×864, 16:9 | ai | White minivan on a road through Sylhet tea gardens, morning | none | decorative | placeholder |
| IMG-003 | static/img/home/hero-airport.webp | Home slideshow, slide 3 | 1536×864, 16:9 | ai | Black SUV at an airport kerb at dusk, suitcase | none | decorative | placeholder |
| IMG-004 | static/img/home/hero-wedding.webp | Home slideshow, slide 4 | 1536×864, 16:9 | ai | White car decorated with marigolds outside a lit wedding venue | none | decorative | placeholder |
| IMG-005 | static/img/home/why-us.webp | Home "Why book with us" | 900×900, 1:1 | ai | Car key handed over in front of a white car, hands only | none | decorative | placeholder |
| IMG-006 | static/img/home/cta-road.webp | Home closing call to action | 1536×864, 16:9 | ai | Highway over a river at blue hour with light trails | none | decorative | placeholder |
| IMG-007 | static/img/cars/axio.webp | Car cards, car page (slug `axio`) | 960×720, 4:3 | ai | Compact white sedan, studio grey background | none | car name | placeholder |
| IMG-008 | static/img/cars/premio.webp | Car cards, car page (slug `premio`) | 960×720, 4:3 | ai | Silver mid-size sedan, studio grey background | none | car name | placeholder |
| IMG-009 | static/img/cars/noah.webp | Car cards, car page (slug `noah`) | 960×720, 4:3 | ai | White 7-seat minivan, studio grey background | none | car name | placeholder |
| IMG-010 | static/img/cars/hiace.webp | Car cards, car page (slug `hiace`) | 960×720, 4:3 | ai | White high-roof passenger van, studio grey background | none | car name | placeholder |
| IMG-011 | static/img/cars/pajero-sport.webp | Car cards, car page (slug `pajero-sport`) | 960×720, 4:3 | ai | Dark grey 7-seat SUV, studio grey background | none | car name | placeholder |
| IMG-012 | static/img/cars/prado.webp | Car cards, car page (slug `prado`) | 960×720, 4:3 | ai | Black full-size SUV, studio grey background | none | car name | placeholder |
| IMG-013 | static/img/services/driver.webp | Service card "Car with a driver" | 800×600, 4:3 | ai | Chauffeur from behind opening a sedan door | none | decorative | placeholder |
| IMG-014 | static/img/services/self-drive.webp | Service card "Self drive" | 800×600, 4:3 | ai | Hands on a steering wheel, countryside road | none | decorative | placeholder |
| IMG-015 | static/img/services/airport.webp | Service card "Airport pickup" | 800×600, 4:3 | ai | Traveller from behind walking to an SUV at arrivals | none | decorative | placeholder |
| IMG-016 | static/img/services/wedding.webp | Service card "Weddings" | 800×600, 4:3 | ai | Car bonnet with roses and marigold garlands | none | decorative | placeholder |
| IMG-017 | static/img/services/corporate.webp | Service card "Corporate" | 800×600, 4:3 | ai | Sedans in front of an office tower | none | decorative | placeholder |
| IMG-018 | static/img/services/road-trip.webp | Service card "Trips outside Dhaka" | 800×600, 4:3 | ai | White SUV on a coastal road by the sea | none | decorative | placeholder |

Car photos can be replaced from `/manage/cars/types/` (upload a photo on
the car type's page); an uploaded photo wins over the file here, so set
that row's Status to `replaced`. A car type with neither shows a line
drawing.
