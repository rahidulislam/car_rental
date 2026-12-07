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
