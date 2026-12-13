# ruff: noqa: E501  (starting copy for editors reads better unwrapped)
"""Starting information pages, in each site language. Editors replace them
in /cms/. Policy pages are samples that describe how Renten works; the
company must check them (ideally with a lawyer) and fill every
[PLACEHOLDER] before going live. No company fact is invented here."""

from __future__ import annotations

from typing import Any

SAMPLE_BN = "এটি নমুনা লেখা। প্রকাশের আগে কোম্পানি নিজের নীতি অনুযায়ী বদলে নেবে।"
SAMPLE_EN = "This is sample text. The company replaces it with its own policy before going live."


def _t(html: str) -> tuple[str, str]:
    return ("text", html)


def _h(text: str) -> tuple[str, str]:
    return ("heading", text)


PAGES: dict[str, list[dict[str, Any]]] = {
    "bn": [
        {
            "slug": "about",
            "title": "আমাদের কথা",
            "menu": True,
            "footer": "company",
            "intro": "আমরা ঢাকাভিত্তিক রেন্ট-এ-কার সার্ভিস। লক্ষ্য একটাই: গাড়ি ভাড়া নেওয়া যেন সহজ, স্বচ্ছ আর নিরাপদ হয়।",
            "body": [
                _h("আমরা কী করি"),
                _t(
                    "<p>চালকসহ বা নিজে চালানোর জন্য সেডান, মাইক্রোবাস আর SUV ভাড়া দিই। শহরের ভেতরের কাজ, এয়ারপোর্ট, বিয়ে, অফিস বা ঢাকার বাইরে ভ্রমণ, সব কিছুর জন্য।</p>"
                ),
                _h("যেভাবে কাজ করি"),
                _t(
                    "<ul><li>বুক করার আগেই পুরো দাম আর জামানত দেখাই।</li><li>শুধু সেই গাড়ি দেখাই যেটা আপনার তারিখে সত্যিই খালি।</li><li>বিকাশ, নগদ বা কার্ডে নিরাপদ পেমেন্ট, সাথে সাথে কনফার্মেশন।</li><li>পিকআপে কাগজ যাচাই করে গাড়ি বুঝিয়ে দিই।</li></ul>"
                ),
                _h("আমাদের গল্প"),
                _t(
                    "<p>[PLACEHOLDER: কোম্পানি কবে, কীভাবে শুরু হলো, কতগুলো গাড়ি, কোন এলাকায় সেবা দেয়।]</p>"
                ),
                (
                    "cta",
                    {
                        "heading": "গাড়ি লাগবে?",
                        "text": "তারিখ দিন, খালি গাড়ি আর পুরো দাম দেখুন।",
                        "button": "খালি গাড়ি খুঁজুন",
                    },
                ),
            ],
        },
        {
            "slug": "contact",
            "title": "যোগাযোগ",
            "menu": True,
            "footer": "company",
            "intro": "বুকিং, দাম বা বিশেষ প্রয়োজনে আমাদের সাথে যোগাযোগ করুন।",
            "body": [
                (
                    "contact",
                    {
                        "heading": "আমাদের পাবেন যেখানে",
                        "text": "ফোনে সবচেয়ে তাড়াতাড়ি উত্তর পাবেন।",
                    },
                ),
                _h("অফিস সময়"),
                _t("<p>[PLACEHOLDER: যেমন, প্রতিদিন সকাল ৮টা থেকে রাত ১০টা।]</p>"),
            ],
        },
        {
            "slug": "faq",
            "title": "সাধারণ প্রশ্ন",
            "menu": True,
            "footer": "company",
            "intro": "বুকিং, পেমেন্ট, কাগজপত্র আর বাতিল নিয়ে যা সবাই জানতে চান।",
            "body": [
                (
                    "faq",
                    {
                        "heading": "বুকিং ও পেমেন্ট",
                        "questions": [
                            {
                                "question": "কীভাবে বুক করব?",
                                "answer": "পিকআপ আর ফেরতের সময় দিন, খালি গাড়ি থেকে একটা বেছে নিন, নাম, মোবাইল আর ইমেইল দিন, তারপর অনলাইনে পেমেন্ট করুন।",
                            },
                            {
                                "question": "কীভাবে পেমেন্ট করব?",
                                "answer": "বিকাশ, নগদ বা কার্ডে অনলাইনে। পেমেন্ট হলেই বুকিং কনফার্ম হয় আর ইমেইলে কনফার্মেশন যায়।",
                            },
                            {
                                "question": "পেমেন্ট না করে গাড়ি ধরে রাখা যায়?",
                                "answer": "বুকিং শুরু করলে গাড়িটি অল্প সময়ের জন্য আপনার জন্য রাখা হয়। এর মধ্যে পেমেন্ট না হলে গাড়িটি আবার অন্যদের জন্য খালি হয়ে যায়।",
                            },
                        ],
                    },
                ),
                (
                    "faq",
                    {
                        "heading": "কাগজপত্র ও পিকআপ",
                        "questions": [
                            {
                                "question": "কী কী কাগজ লাগবে?",
                                "answer": "জাতীয় পরিচয়পত্র (NID)। নিজে চালালে বৈধ ড্রাইভিং লাইসেন্সও লাগবে। পিকআপের সময় মূল কাগজ দেখাতে হবে।",
                            },
                            {
                                "question": "চালকসহ নিলে চালকের খরচ কি আলাদা?",
                                "answer": "চালকের খরচ দামের মধ্যেই দেখানো হয়, বুক করার আগেই। [PLACEHOLDER: চালকের খাবার বা রাতে থাকার নিয়ম।]",
                            },
                        ],
                    },
                ),
                (
                    "faq",
                    {
                        "heading": "বাতিল ও ফেরত",
                        "questions": [
                            {
                                "question": "বুকিং বাতিল করলে টাকা ফেরত পাব?",
                                "answer": "পিকআপের কত আগে বাতিল করছেন তার ওপর নির্ভর করে। প্রতিটি গাড়ির পেজে বাতিলের নিয়ম লেখা আছে। বাতিল করতে আমাদের ফোন করুন।",
                            },
                            {
                                "question": "জামানত কবে ফেরত পাব?",
                                "answer": "গাড়ি ঠিক সময়ে আর ভালো অবস্থায় ফেরত দিলে জামানত ফেরত দেওয়া হয়। [PLACEHOLDER: কত দিনের মধ্যে।]",
                            },
                        ],
                    },
                ),
            ],
        },
        {
            "slug": "terms",
            "title": "শর্তাবলি",
            "menu": False,
            "footer": "policies",
            "intro": SAMPLE_BN,
            "body": [
                _h("১. বুকিং"),
                _t(
                    "<p>অনলাইনে পেমেন্ট সম্পন্ন হলে বুকিং কনফার্ম হয়। বুকিংয়ের তথ্য আর পেমেন্টের রসিদ ইমেইলে পাঠানো হয়।</p>"
                ),
                _h("২. চালক ও কাগজপত্র"),
                _t(
                    "<p>পিকআপে জাতীয় পরিচয়পত্র দেখাতে হবে। নিজে চালালে বৈধ ড্রাইভিং লাইসেন্স লাগবে। সর্বনিম্ন বয়স: [PLACEHOLDER]।</p>"
                ),
                _h("৩. জামানত"),
                _t(
                    "<p>প্রতিটি গাড়ির জামানত তার পেজে দেখানো হয়। গাড়ি ঠিক সময়ে আর ভালো অবস্থায় ফেরত দিলে জামানত ফেরত দেওয়া হয়।</p>"
                ),
                _h("৪. দেরিতে ফেরত, জ্বালানি ও ক্ষতি"),
                _t(
                    "<p>[PLACEHOLDER: দেরিতে ফেরতের চার্জ, জ্বালানির নিয়ম, দুর্ঘটনা বা ক্ষতির দায়।]</p>"
                ),
                _h("৫. বাতিল"),
                _t(
                    '<p>বাতিলের নিয়ম আর ফেরতের হার <a href="/bn/refund-policy/">রিফান্ড নীতি</a>-তে দেওয়া আছে।</p>'
                ),
            ],
        },
        {
            "slug": "refund-policy",
            "title": "রিফান্ড ও বাতিল নীতি",
            "menu": False,
            "footer": "policies",
            "intro": SAMPLE_BN,
            "body": [
                _h("বুকিং বাতিল"),
                _t(
                    "<p>বাতিল করতে আমাদের ফোন করুন। কত টাকা ফেরত পাবেন তা নির্ভর করে পিকআপের কত আগে বাতিল করছেন তার ওপর। প্রতিটি গাড়ির পেজে সেই গাড়ির নিয়ম দেওয়া আছে, যেমন: ৪৮ ঘণ্টা আগে বাতিল করলে পুরো টাকা ফেরত।</p>"
                ),
                _h("জামানত ফেরত"),
                _t(
                    "<p>গাড়ি ফেরতের পর যাচাই শেষে জামানত ফেরত দেওয়া হয়। [PLACEHOLDER: কত কর্মদিবসের মধ্যে।]</p>"
                ),
                _h("যেভাবে টাকা ফেরত যায়"),
                _t(
                    "<p>যে মাধ্যমে পেমেন্ট করেছিলেন (বিকাশ, নগদ বা কার্ড), সাধারণত সেই মাধ্যমেই টাকা ফেরত পাঠানো হয়। [PLACEHOLDER: সময়সীমা।]</p>"
                ),
                _h("পেমেন্টের পর গাড়ি না পাওয়া গেলে"),
                _t(
                    "<p>খুব কম ক্ষেত্রে পেমেন্ট শেষ হওয়ার আগেই গাড়িটি অন্য কেউ নিয়ে নিতে পারে। তখন আমরা আপনার সাথে যোগাযোগ করে অন্য গাড়ি দিই অথবা পুরো টাকা ফেরত দিই।</p>"
                ),
            ],
        },
        {
            "slug": "privacy",
            "title": "গোপনীয়তা নীতি",
            "menu": False,
            "footer": "policies",
            "intro": SAMPLE_BN,
            "body": [
                _h("আমরা কী তথ্য রাখি"),
                _t(
                    "<ul><li>বুকিংয়ের জন্য: নাম, মোবাইল নম্বর, ইমেইল, ভাষা।</li><li>পিকআপে: জাতীয় পরিচয়পত্র ও ড্রাইভিং লাইসেন্সের তথ্য বা ছবি।</li><li>পেমেন্ট: পেমেন্ট গেটওয়ে থেকে পাওয়া লেনদেনের নম্বর আর মাধ্যম। কার্ড নম্বর আমরা রাখি না।</li></ul>"
                ),
                _h("কেন রাখি"),
                _t(
                    "<p>বুকিং কনফার্ম করা, গাড়ি বুঝিয়ে দেওয়া, ইমেইলে বুকিংয়ের তথ্য পাঠানো, আর আইন মেনে হিসাব রাখার জন্য।</p>"
                ),
                _h("কার সাথে শেয়ার করি"),
                _t(
                    "<p>শুধু সেবা দেওয়ার জন্য যতটুকু দরকার: পেমেন্ট গেটওয়ে, ইমেইল পাঠানোর সেবা, আর আইনগতভাবে চাওয়া হলে সরকারি কর্তৃপক্ষ। আমরা তথ্য বিক্রি করি না।</p>"
                ),
                _h("কুকি"),
                _t(
                    "<p>সাইট চালাতে প্রয়োজনীয় কুকি ব্যবহার হয়, যেমন ফর্মের নিরাপত্তা। ডার্ক বা লাইট মোডের পছন্দ আপনার ব্রাউজারেই থাকে।</p>"
                ),
                _h("আপনার অধিকার ও যোগাযোগ"),
                _t(
                    "<p>আপনার তথ্য দেখতে, ঠিক করতে বা মুছতে চাইলে যোগাযোগ করুন: [PLACEHOLDER: ইমেইল বা ফোন]।</p>"
                ),
            ],
        },
    ],
    "en": [
        {
            "slug": "about",
            "title": "About us",
            "menu": True,
            "footer": "company",
            "intro": "We are a Dhaka rent-a-car service. Our aim is simple: renting a car should be easy, clear and safe.",
            "body": [
                _h("What we do"),
                _t(
                    "<p>We rent sedans, microbuses and SUVs with a driver or for self drive: for errands in town, airport runs, weddings, offices or trips outside Dhaka.</p>"
                ),
                _h("How we work"),
                _t(
                    "<ul><li>The full price and deposit are shown before you book.</li><li>You only see cars that are really free for your dates.</li><li>Secure payment by bKash, Nagad or card, confirmed at once.</li><li>We check your papers at pickup and hand over the car.</li></ul>"
                ),
                _h("Our story"),
                _t(
                    "<p>[PLACEHOLDER: when and how the company started, fleet size, areas served.]</p>"
                ),
                (
                    "cta",
                    {
                        "heading": "Need a car?",
                        "text": "Pick your dates and see free cars and the full price.",
                        "button": "Find free cars",
                    },
                ),
            ],
        },
        {
            "slug": "contact",
            "title": "Contact",
            "menu": True,
            "footer": "company",
            "intro": "Get in touch about a booking, a price or a special request.",
            "body": [
                (
                    "contact",
                    {
                        "heading": "Where to find us",
                        "text": "Phone is the fastest way to reach us.",
                    },
                ),
                _h("Opening hours"),
                _t("<p>[PLACEHOLDER: for example, every day 8 am to 10 pm.]</p>"),
            ],
        },
        {
            "slug": "faq",
            "title": "FAQ",
            "menu": True,
            "footer": "company",
            "intro": "What people ask about booking, payment, papers and cancelling.",
            "body": [
                (
                    "faq",
                    {
                        "heading": "Booking and payment",
                        "questions": [
                            {
                                "question": "How do I book?",
                                "answer": "Enter your pickup and return times, pick a free car, give your name, mobile and email, then pay online.",
                            },
                            {
                                "question": "How do I pay?",
                                "answer": "Online with bKash, Nagad or card. Your booking is confirmed as soon as you pay, and a confirmation is emailed to you.",
                            },
                            {
                                "question": "Can I hold a car without paying?",
                                "answer": "When you start a booking the car is kept for you for a short time. If you do not pay in that time, it becomes free for others again.",
                            },
                        ],
                    },
                ),
                (
                    "faq",
                    {
                        "heading": "Papers and pickup",
                        "questions": [
                            {
                                "question": "What papers do I need?",
                                "answer": "Your national ID (NID). For self drive, a valid driving licence too. Show the originals at pickup.",
                            },
                            {
                                "question": "Is the driver charged separately?",
                                "answer": "The driver's charge is part of the price you see before booking. [PLACEHOLDER: rules for the driver's meals or overnight stays.]",
                            },
                        ],
                    },
                ),
                (
                    "faq",
                    {
                        "heading": "Cancelling and refunds",
                        "questions": [
                            {
                                "question": "Can I cancel and get a refund?",
                                "answer": "It depends on how long before pickup you cancel. Each car's page shows its rules. Call us to cancel.",
                            },
                            {
                                "question": "When do I get the deposit back?",
                                "answer": "When the car comes back on time and in good shape. [PLACEHOLDER: within how many days.]",
                            },
                        ],
                    },
                ),
            ],
        },
        {
            "slug": "terms",
            "title": "Terms and conditions",
            "menu": False,
            "footer": "policies",
            "intro": SAMPLE_EN,
            "body": [
                _h("1. Booking"),
                _t(
                    "<p>A booking is confirmed once the online payment completes. The booking details and payment receipt are emailed to you.</p>"
                ),
                _h("2. Drivers and papers"),
                _t(
                    "<p>Show your national ID at pickup. Self drive needs a valid driving licence. Minimum age: [PLACEHOLDER].</p>"
                ),
                _h("3. Deposit"),
                _t(
                    "<p>Each car's page shows its deposit. It is refunded when the car comes back on time and in good shape.</p>"
                ),
                _h("4. Late return, fuel and damage"),
                _t(
                    "<p>[PLACEHOLDER: late return charges, fuel rules, liability for accidents or damage.]</p>"
                ),
                _h("5. Cancelling"),
                _t(
                    '<p>Cancellation rules and refund rates are in the <a href="/en/refund-policy/">refund policy</a>.</p>'
                ),
            ],
        },
        {
            "slug": "refund-policy",
            "title": "Refund and cancellation policy",
            "menu": False,
            "footer": "policies",
            "intro": SAMPLE_EN,
            "body": [
                _h("Cancelling a booking"),
                _t(
                    "<p>Call us to cancel. How much comes back depends on how long before pickup you cancel. Each car's page shows that car's rules, for example a full refund 48 hours or more before pickup.</p>"
                ),
                _h("Deposit refund"),
                _t(
                    "<p>The deposit is refunded after the car is returned and checked. [PLACEHOLDER: within how many working days.]</p>"
                ),
                _h("How refunds are paid"),
                _t(
                    "<p>Usually to the method you paid with (bKash, Nagad or card). [PLACEHOLDER: time frame.]</p>"
                ),
                _h("If the car is gone after you pay"),
                _t(
                    "<p>Rarely, someone else may take the car before your payment completes. We then contact you to offer another car or a full refund.</p>"
                ),
            ],
        },
        {
            "slug": "privacy",
            "title": "Privacy policy",
            "menu": False,
            "footer": "policies",
            "intro": SAMPLE_EN,
            "body": [
                _h("What we keep"),
                _t(
                    "<ul><li>For bookings: name, mobile number, email, language.</li><li>At pickup: national ID and driving licence details or photos.</li><li>Payments: the transaction number and method from the payment gateway. We do not keep card numbers.</li></ul>"
                ),
                _h("Why we keep it"),
                _t(
                    "<p>To confirm bookings, hand over cars, email your booking details and keep the records the law requires.</p>"
                ),
                _h("Who we share it with"),
                _t(
                    "<p>Only what the service needs: the payment gateway, the email service, and authorities when the law requires. We never sell your data.</p>"
                ),
                _h("Cookies"),
                _t(
                    "<p>We use the cookies the site needs to work, such as form security. Your dark or light mode choice stays in your browser.</p>"
                ),
                _h("Your rights and contact"),
                _t(
                    "<p>To see, correct or delete your data, contact: [PLACEHOLDER: email or phone].</p>"
                ),
            ],
        },
    ],
}
