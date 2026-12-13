# ruff: noqa: E501  (starting copy for editors reads better unwrapped)
"""Starting content for a new company's home page, in each site language.
Editors change it in /cms/ afterwards. Facts about the company (prices,
phone, address) are never written here: blocks read them live."""

from __future__ import annotations

from typing import Any

HOME_CONTENT: dict[str, dict[str, Any]] = {
    "bn": {
        "title": "হোম",
        "body": [
            (
                "hero_search",
                {
                    "eyebrow": "",
                    "heading": "তারিখ দিন, খালি গাড়ি দেখুন, এখনই বুক করুন",
                    "text": "চালকসহ বা নিজে চালিয়ে। দাম আগেই দেখা যায়, লুকানো খরচ নেই।",
                },
            ),
            ("fleet", {"heading": "আমাদের গাড়ি", "text": ""}),
            (
                "steps",
                {
                    "heading": "৩ ধাপে বুকিং",
                    "steps": [
                        {
                            "title": "তারিখ দিন",
                            "text": "ওই সময়ে কোন গাড়ি খালি আর মোট দাম কত, সাথে সাথে দেখবেন।",
                        },
                        {
                            "title": "পেমেন্ট করুন",
                            "text": "বিকাশ, নগদ বা কার্ডে। পেমেন্ট হলেই বুকিং কনফার্ম।",
                        },
                        {
                            "title": "কাগজ দেখিয়ে গাড়ি নিন",
                            "text": "পিকআপে এনআইডি ও লাইসেন্স যাচাই, তারপর রওনা।",
                        },
                    ],
                },
            ),
            (
                "payments",
                {
                    "heading": "নিরাপদ পেমেন্ট",
                    "methods": ["বিকাশ", "নগদ", "রকেট", "Visa / Mastercard"],
                },
            ),
            (
                "call",
                {
                    "heading": "বড় দল, বিয়ে বা মাসিক ভাড়া?",
                    "text": "ফোন করুন, আমরা দাম ঠিক করে দেব।",
                },
            ),
        ],
    },
    "en": {
        "title": "Home",
        "body": [
            (
                "hero_search",
                {
                    "eyebrow": "",
                    "heading": "Pick your dates, see free cars, book now",
                    "text": "With a driver or self drive. See the full price first, "
                    "with no hidden charges.",
                },
            ),
            ("fleet", {"heading": "Our cars", "text": ""}),
            (
                "steps",
                {
                    "heading": "Book in 3 steps",
                    "steps": [
                        {
                            "title": "Pick your dates",
                            "text": "See at once which cars are free and the "
                            "full price.",
                        },
                        {
                            "title": "Pay online",
                            "text": "With bKash, Nagad or card. Your booking is "
                            "confirmed as soon as you pay.",
                        },
                        {
                            "title": "Show your papers and drive",
                            "text": "We check your NID and licence at pickup, "
                            "then you are on your way.",
                        },
                    ],
                },
            ),
            (
                "payments",
                {
                    "heading": "Secure payment",
                    "methods": ["bKash", "Nagad", "Rocket", "Visa / Mastercard"],
                },
            ),
            (
                "call",
                {
                    "heading": "A big group, a wedding or a monthly rental?",
                    "text": "Call us and we will work out a price.",
                },
            ),
        ],
    },
}


HERO_SLIDES = {
    "bn": {
        "search_heading": "কোথা থেকে, কবে যাবেন?",
        "slides": [
            {
                "scene": "city",
                "eyebrow": "ঢাকার ভেতরে, যখন খুশি",
                "heading": "তারিখ দিন, খালি গাড়ি দেখুন, এখনই বুক করুন",
                "text": "চালকসহ বা নিজে চালিয়ে। দাম আগেই দেখা যায়, লুকানো খরচ নেই।",
                "button": "গাড়ি খুঁজুন",
                "link": "fleet",
                "link_text": "সব গাড়ি দেখুন",
            },
            {
                "scene": "hills",
                "eyebrow": "ঢাকার বাইরে ভ্রমণ",
                "heading": "পরিবার নিয়ে সিলেট, কক্সবাজার বা যেকোনো জেলায়",
                "text": "৭ থেকে ১২ সিটের মাইক্রোবাস, অভিজ্ঞ চালকসহ। লম্বা যাত্রায় আরাম।",
                "button": "ভ্রমণের গাড়ি খুঁজুন",
                "link": "services",
                "link_text": "আমাদের সেবা",
            },
            {
                "scene": "airport",
                "eyebrow": "এয়ারপোর্ট পিকআপ ও ড্রপ",
                "heading": "ফ্লাইট নামার আগেই গাড়ি অপেক্ষায়",
                "text": "শাহজালাল বিমানবন্দরে সময়মতো পিকআপ, লাগেজের জায়গাসহ এসইউভি।",
                "button": "এয়ারপোর্টের গাড়ি খুঁজুন",
                "link": "faq",
                "link_text": "সাধারণ প্রশ্ন",
            },
            {
                "scene": "wedding",
                "eyebrow": "বিয়ে ও অনুষ্ঠান",
                "heading": "বিশেষ দিনের জন্য সাজানো গাড়ি",
                "text": "পরিষ্কার, সুন্দর করে সাজানো গাড়ি আর ভদ্র চালক। আগে থেকে বুক করে নিশ্চিন্ত থাকুন।",
                "button": "তারিখ দিয়ে খুঁজুন",
                "link": "services",
                "link_text": "সব সেবা দেখুন",
            },
        ],
    },
    "en": {
        "search_heading": "Where from, and when?",
        "slides": [
            {
                "scene": "city",
                "eyebrow": "Around Dhaka, any time",
                "heading": "Pick your dates, see free cars, book now",
                "text": "With a driver or self drive. See the full price first, with no hidden charges.",
                "button": "Find a car",
                "link": "fleet",
                "link_text": "See all cars",
            },
            {
                "scene": "hills",
                "eyebrow": "Trips outside Dhaka",
                "heading": "Take the family to Sylhet, Cox's Bazar or any district",
                "text": "7 to 12 seat microbuses with experienced drivers. Comfort on long roads.",
                "button": "Find a trip car",
                "link": "services",
                "link_text": "Our services",
            },
            {
                "scene": "airport",
                "eyebrow": "Airport pickup and drop",
                "heading": "Your car is waiting before you land",
                "text": "On-time pickup at Shahjalal Airport, in an SUV with room for your luggage.",
                "button": "Find an airport car",
                "link": "faq",
                "link_text": "Common questions",
            },
            {
                "scene": "wedding",
                "eyebrow": "Weddings and events",
                "heading": "Decorated cars for your special day",
                "text": "Clean, beautifully decorated cars and polite drivers. Book early and relax.",
                "button": "Search by date",
                "link": "services",
                "link_text": "All services",
            },
        ],
    },
}


SERVICES = {
    "bn": {
        "heading": "যেভাবে চান, সেভাবে যান",
        "text": "শহরের কাজ থেকে দূরের ভ্রমণ, সব কিছুর জন্য গাড়ি আছে।",
        "services": [
            {
                "icon": "driver",
                "title": "চালকসহ গাড়ি",
                "text": "অভিজ্ঞ চালক গাড়ি চালাবেন, আপনি শুধু যাত্রা উপভোগ করুন।",
            },
            {
                "icon": "car",
                "title": "নিজে চালান",
                "text": "বৈধ লাইসেন্স থাকলে নিজের মতো করে গাড়ি চালান।",
            },
            {
                "icon": "plane",
                "title": "এয়ারপোর্ট পিকআপ ও ড্রপ",
                "text": "ফ্লাইটের সময় অনুযায়ী বিমানবন্দরে গাড়ি পৌঁছে যাবে।",
            },
            {
                "icon": "heart",
                "title": "বিয়ে ও অনুষ্ঠান",
                "text": "বিশেষ দিনের জন্য পরিষ্কার, সাজানো গাড়ি।",
            },
            {
                "icon": "briefcase",
                "title": "কর্পোরেট ও মাসিক ভাড়া",
                "text": "অফিসের জন্য দীর্ঘ মেয়াদে গাড়ি, মাসিক বিলে।",
            },
            {
                "icon": "road",
                "title": "ঢাকার বাইরে ভ্রমণ",
                "text": "কক্সবাজার, সিলেট বা যেকোনো জেলায় পরিবার নিয়ে ঘুরে আসুন।",
            },
        ],
    },
    "en": {
        "heading": "Travel the way you want",
        "text": "From errands in town to long trips, there is a car for it.",
        "services": [
            {
                "icon": "driver",
                "title": "Car with a driver",
                "text": "An experienced driver takes the wheel; you enjoy the ride.",
            },
            {
                "icon": "car",
                "title": "Self drive",
                "text": "With a valid licence, drive on your own schedule.",
            },
            {
                "icon": "plane",
                "title": "Airport pickup and drop",
                "text": "A car meets your flight at the airport.",
            },
            {
                "icon": "heart",
                "title": "Weddings and events",
                "text": "Clean, decorated cars for your special day.",
            },
            {
                "icon": "briefcase",
                "title": "Corporate and monthly",
                "text": "Cars for your office on a monthly bill.",
            },
            {
                "icon": "road",
                "title": "Trips outside Dhaka",
                "text": "Take the family to Cox's Bazar, Sylhet or any district.",
            },
        ],
    },
}

FEATURES = {
    "bn": {
        "heading": "কেন আমাদের সাথে বুক করবেন",
        "text": "বুক করার আগেই সব জানুন। পরে কোনো চমক নেই।",
        "features": [
            {
                "icon": "tag",
                "title": "আগেই পুরো দাম",
                "text": "ভাড়া, চালক আর জামানত বুক করার আগেই দেখা যায়।",
            },
            {
                "icon": "shield",
                "title": "নিরাপদ পেমেন্ট",
                "text": "বিকাশ, নগদ বা কার্ডে পেমেন্ট, সাথে সাথে কনফার্মেশন।",
            },
            {
                "icon": "calendar",
                "title": "খালি গাড়িই দেখায়",
                "text": "আপনার তারিখে যে গাড়ি সত্যিই খালি, শুধু সেগুলো।",
            },
            {
                "icon": "check",
                "title": "ফেরতযোগ্য জামানত",
                "text": "গাড়ি ঠিকঠাক ফেরত দিলে জামানত ফেরত।",
            },
        ],
    },
    "en": {
        "heading": "Why book with us",
        "text": "Know everything before you book. No surprises later.",
        "features": [
            {
                "icon": "tag",
                "title": "Full price up front",
                "text": "Rent, driver and deposit are shown before you book.",
            },
            {
                "icon": "shield",
                "title": "Secure payment",
                "text": "Pay with bKash, Nagad or card and get confirmed at once.",
            },
            {
                "icon": "calendar",
                "title": "Only free cars",
                "text": "You only see cars that are really free for your dates.",
            },
            {
                "icon": "check",
                "title": "Refundable deposit",
                "text": "Return the car in good shape and the deposit comes back.",
            },
        ],
    },
}

LOCATIONS = {
    "bn": {"heading": "পিকআপের জায়গা", "text": "আপনার কাছের জায়গা থেকে গাড়ি নিন।"},
    "en": {
        "heading": "Pickup points",
        "text": "Collect your car from a place near you.",
    },
}

FAQ = {
    "bn": {
        "heading": "সাধারণ প্রশ্ন",
        "questions": [
            {
                "question": "গাড়ি নিতে কী কী কাগজ লাগবে?",
                "answer": "জাতীয় পরিচয়পত্র (NID)। নিজে চালালে বৈধ ড্রাইভিং লাইসেন্সও লাগবে। পিকআপের সময় আমরা মূল কাগজ দেখে মিলিয়ে নিই।",
            },
            {
                "question": "কীভাবে পেমেন্ট করব?",
                "answer": "বুক করার সময় বিকাশ, নগদ বা কার্ডে অনলাইনে পেমেন্ট করুন। পেমেন্ট হলেই বুকিং কনফার্ম হয়, আর ইমেইলে কনফার্মেশন যায়।",
            },
            {
                "question": "জামানত কি ফেরত পাব?",
                "answer": "হ্যাঁ। গাড়ি ঠিক সময়ে আর ভালো অবস্থায় ফেরত দিলে জামানত ফেরত দেওয়া হয়। জামানতের পরিমাণ প্রতিটি গাড়ির পেজে লেখা আছে।",
            },
            {
                "question": "বুকিং বাতিল করলে টাকা ফেরত পাব?",
                "answer": "পিকআপের কত আগে বাতিল করছেন তার ওপর নির্ভর করে। প্রতিটি গাড়ির পেজে বাতিলের নিয়ম দেওয়া আছে। বাতিল করতে আমাদের ফোন করুন।",
            },
            {
                "question": "আমার বুকিং কোথায় দেখব?",
                "answer": "উপরের মেনুতে “আমার বুকিং” এ যান, যে ইমেইলে বুক করেছিলেন সেটি দিন। আপনার সব বুকিংয়ের লিংক ইমেইলে চলে যাবে।",
            },
        ],
    },
    "en": {
        "heading": "Common questions",
        "questions": [
            {
                "question": "What papers do I need?",
                "answer": "Your national ID (NID). For self drive, a valid driving licence too. We check the originals at pickup.",
            },
            {
                "question": "How do I pay?",
                "answer": "Pay online with bKash, Nagad or card when you book. Your booking is confirmed as soon as you pay, and a confirmation is emailed to you.",
            },
            {
                "question": "Do I get the deposit back?",
                "answer": "Yes. Return the car on time and in good shape and the deposit is refunded. Each car's page shows its deposit.",
            },
            {
                "question": "Can I cancel and get a refund?",
                "answer": "It depends on how long before pickup you cancel. Each car's page shows its cancellation rules. Call us to cancel.",
            },
            {
                "question": "Where can I see my booking?",
                "answer": "Open “My bookings” in the menu and enter the email you booked with. We email you a link to all your bookings.",
            },
        ],
    },
}

CTA = {
    "bn": {
        "heading": "আপনার পরের যাত্রা কবে?",
        "text": "তারিখ দিন, খালি গাড়ি আর পুরো দাম সাথে সাথে দেখুন।",
        "button": "খালি গাড়ি খুঁজুন",
    },
    "en": {
        "heading": "When is your next trip?",
        "text": "Pick your dates and see free cars and the full price at once.",
        "button": "Find free cars",
    },
}


def _arrange() -> None:
    """Order of the starting sections: slideshow with search, services, cars, steps, why us,
    pickup points, questions, payments, call, closing call to action."""
    for code in ("bn", "en"):
        body = dict(HOME_CONTENT[code]["body"])
        HOME_CONTENT[code]["body"] = [
            ("hero_slides", HERO_SLIDES[code]),
            ("services", SERVICES[code]),
            ("fleet", body["fleet"]),
            ("steps", body["steps"]),
            ("features", FEATURES[code]),
            ("locations", LOCATIONS[code]),
            ("faq", FAQ[code]),
            ("payments", body["payments"]),
            ("call", body["call"]),
            ("cta", CTA[code]),
        ]


_arrange()
