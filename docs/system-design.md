<!--
Exported from the "Renten — SaaS System Design & Requirements" doc:
https://claude.ai/artifact/6E9hhm6yGtcbBEvyjxrqdW (revision 37, exported 2026-11-30).
The six diagrams in the source doc are not part of the export and show as "[embedded content: …]" placeholders below; open the doc to see them.
When the design changes, update the source doc and re-export this file in the same PR.
-->

# Renten — SaaS System Design & Requirements

Nov 30, 2026 · @Md Rahidul Islam

## সারসংক্ষেপ

Renten হবে বাংলাদেশের rent-a-car কোম্পানিগুলোর জন্য একটি multi-tenant SaaS: প্রতিটি কোম্পানি নিজের ব্র্যান্ডেড বুকিং ওয়েবসাইট, ফ্লিট ম্যানেজমেন্ট আর বিকাশ/নগদ/কার্ড পেমেন্ট পাবে, মাসিক সাবস্ক্রিপশনে।

**লক্ষ্য**

- একটি কোডবেস থেকে শত শত কোম্পানিকে আলাদা ডেটা, ডোমেইন আর ব্র্যান্ডিং দিয়ে সার্ভ করা।
- ডাবল বুকিং শূন্য: ডেটাবেস লেভেলে availability নিশ্চিত করা।
- একজন নতুন কোম্পানি ১৫ মিনিটের মধ্যে সাইন আপ করে প্রথম গাড়ি লিস্ট করতে পারবে।
- বাংলা-প্রথম: ভাষা, সংখ্যা, টাকা আর দেশি পেমেন্ট।

**মূল আর্কিটেকচার সিদ্ধান্ত**

| বিষয় | সিদ্ধান্ত |
| --- | --- |
| ধরন | Modular monolith (Django 6 + Wagtail), পরে দরকার হলে সার্ভিস আলাদা |
| Multi-tenancy | Schema-per-tenant (`django-tenants`, PostgreSQL) |
| Frontend | Server-rendered: Tailwind v4 + htmx; মোবাইল অ্যাপের জন্য DRF API |
| Async কাজ | Celery + Redis, transactional outbox |
| পেমেন্ট | Gateway adapter: SSLCommerz, bKash, Nagad; পরে Stripe |
| হোস্টিং | Docker, managed PostgreSQL, S3-compatible storage, Caddy (custom domain + অটো TLS) |

**স্কোপের বাইরে (v1):** GPS ট্র্যাকিং, ড্রাইভার অ্যাপ, মার্কেটপ্লেস (একাধিক কোম্পানির গাড়ি একসাথে দেখানো), অ্যাকাউন্টিং।

## ব্যবহারকারী ও ভূমিকা

সিস্টেমে দুই স্তরের ব্যবহারকারী: প্ল্যাটফর্ম (আপনার টিম) আর টেন্যান্ট (প্রতিটি rent-a-car কোম্পানি)। এক স্তরের লগইন অন্য স্তরে কাজ করে না।

| ভূমিকা | কোথায় থাকে | যা করতে পারে |
| --- | --- | --- |
| Platform admin | public schema | টেন্যান্ট অনুমোদন/সাসপেন্ড, প্ল্যান ও বিলিং, সাপোর্টের জন্য অডিট-লগড impersonation |
| Platform support | public schema | টেন্যান্ট তথ্য দেখা (read-only), টিকেট |
| Tenant owner | tenant schema | সব কিছু + সাবস্ক্রিপশন, পেমেন্ট ক্রেডেনশিয়াল, ডোমেইন, স্টাফ |
| Tenant manager | tenant schema | ফ্লিট, দাম, বুকিং, রিফান্ড, রিপোর্ট |
| Front-desk staff | tenant schema | বুকিং তৈরি/পিকআপ/রিটার্ন, ডকুমেন্ট যাচাই |
| Content editor | tenant schema | শুধু Wagtail পেজ, ব্লগ, অফার |
| Chauffeur | tenant schema | নিজের অ্যাসাইনমেন্ট দেখা, ট্রিপ শুরু/শেষ মার্ক করা (v2) |
| Customer | tenant schema | গাড়ি খোঁজা, বুক ও পেমেন্ট, ডকুমেন্ট আপলোড, নিজের বুকিং |

কাস্টমার অ্যাকাউন্ট টেন্যান্ট-ভিত্তিক: একই মোবাইল নম্বর দুই কোম্পানিতে দুটি আলাদা অ্যাকাউন্ট। এতে ডেটা আলাদা থাকে, আর এক কোম্পানি অন্যটির কাস্টমার দেখতে পায় না।

## Functional requirements

P0 = MVP-তে লাগবেই, P1 = প্রথম পেইড কাস্টমারের আগে, P2 = পরে। FR-নম্বরগুলো টিকিট ও টেস্টে রেফারেন্স হিসেবে ব্যবহার করবেন।

### ক. রেন্টাল কোর (প্রতি টেন্যান্ট)

| ID | রিকোয়ারমেন্ট | Priority |
| --- | --- | --- |
| FR-01 | লোকেশন, গাড়ির ক্যাটাগরি, গাড়ি (রেজিস্ট্রেশন নম্বর সহ) ম্যানেজ করা | P0 |
| FR-02 | তারিখ ও লোকেশন দিয়ে খালি গাড়ি খোঁজা; শুধু পুরো সময়ে খালি গাড়ি দেখানো | P0 |
| FR-03 | দাম: দৈনিক বেস, সিজন/উইকএন্ড রেট, দীর্ঘ মেয়াদে ছাড়, কিমি সীমা ও অতিরিক্ত কিমির চার্জ | P0 |
| FR-04 | Extra (প্রতিদিন বা একবার), চালকসহ সার্ভিস, জামানত | P0 |
| FR-05 | অনলাইন বুকিং: ১৫ মিনিটের hold → পেমেন্ট → confirm | P0 |
| FR-06 | কাউন্টার/ফোন বুকিং (স্টাফ তৈরি করে, ক্যাশ/পরে পেমেন্ট) | P0 |
| FR-07 | পিকআপ/রিটার্ন চেক: ওডোমিটার, জ্বালানি, ছবি, ক্ষতির নোট, ফাইনাল বিল | P0 |
| FR-08 | বাতিল, পরিবর্তন, রিফান্ড ও জামানত ফেরত নীতিমালা অনুযায়ী | P0 |
| FR-09 | কাস্টমার KYC: এনআইডি/পাসপোর্ট ও লাইসেন্স আপলোড, স্টাফের যাচাই, ব্লকলিস্ট | P0 |
| FR-10 | রকণাবেক্ষণ/মেরামতের জন্য গাড়ি ব্লক করা | P0 |
| FR-11 | ক্যালেন্ডার ভিউ: কোন গাড়ি কবে ব্যস্ত | P0 |
| FR-12 | SMS ও ইমেইল নোটিফিকেশন (কনফার্ম, রিমাইন্ডার, রিসিদ) | P0 |
| FR-13 | Wagtail CMS: হোম, লোকেশন, ব্লগ, FAQ, অফার পেজ | P1 |
| FR-14 | রিপোর্ট: আয়, গাড়ির ব্যবহারের হার, বকেয়া, CSV এক্সপোর্ট | P1 |
| FR-15 | চালক ম্যানেজমেন্ট ও অ্যাসাইনমেন্ট | P1 |
| FR-16 | কুপন ও প্রোমো কোড | P1 |
| FR-17 | রিভিউ ও রেটিং | P2 |
| FR-18 | কর্পোরেট অ্যাকাউন্ট ও মাসিক ইনভয়েস | P2 |

### খ. SaaS প্ল্যাটফর্ম

| ID | রিকোয়ারমেন্ট | Priority |
| --- | --- | --- |
| SR-01 | সেল্ফ সাইন আপ: কোম্পানির নাম → সাবডোমেইন (`<slug>.renten.app`) → schema তৈরি → অনবোর্ডিং উইজার্ড | P0 |
| SR-02 | প্ল্যান ও লিমিট (গাড়ি, স্টাফ, লোকেশন, মাসিক বুকিং, SMS) কোডে প্রয়োগ | P0 |
| SR-03 | ফ্রি ট্রায়াল (১৪ দিন), তারপর সাবস্ক্রিপশন; বিল বাকি হলে grace period → read-only → suspend | P0 |
| SR-04 | প্ল্যাটফর্ম বিলিং: মাসিক/বার্ষিক, ইনভয়েস, বিকাশ/কার্ডে পেমেন্ট, আপগ্রেড/ডাউনগ্রেড | P0 |
| SR-05 | টেন্যান্ট ব্র্যান্ডিং: লোগো, অ্যাকসেন্ট রঙ, ফ্যাভিকন, যোগাযোগের তথ্য | P0 |
| SR-06 | টেন্যান্টের নিজস্ব পেমেন্ট গেটওয়ে ক্রেডেনশিয়াল (টাকা সরাসরি কোম্পানির অ্যাকাউন্টে) | P0 |
| SR-07 | স্টাফ ইনভাইট ও রোল-ভিত্তিক অনুমতি | P0 |
| SR-08 | প্ল্যাটফর্ম অ্যাডমিন কনসোল: টেন্যান্ট লিস্ট, MRR, ব্যবহার, সাসপেন্ড | P0 |
| SR-09 | কাস্টম ডোমেইন (`rentacar-dhaka.com`), অটো SSL | P1 |
| SR-10 | অডিট লগ: কে কখন কী বদলালো | P1 |
| SR-11 | টেন্যান্ট ডেটা এক্সপোর্ট ও অ্যাকাউন্ট মুছে ফেলা (৩০ দিনের soft delete) | P1 |
| SR-12 | অ্যাপের ভেতরে সাপোর্ট টিকেট ও ঘোষণা | P2 |
| SR-13 | পাবলিক API ও ওয়েবহুক (Pro প্ল্যান) | P2 |
| SR-14 | হোয়াইট-লেবেল মোবাইল অ্যাপ (Flutter) | P2 |

## Use case analysis

মোট ২৪টি use case চারজন actor-এর মধ্যে ভাগ করা। সবচেয়ে ঝুঁকিপূর্ণ চারটির (UC-C3, UC-T5, UC-T6, UC-P1) পূর্ণ flow নিচে দেওয়া আছে।

### Use case তালিকা

| ID | Actor | Use case | FR/SR |
| --- | --- | --- | --- |
| UC-C1 | Customer | তারিখ ও লোকেশন দিয়ে গাড়ি খোঁজা ও ফিল্টার | FR-02 |
| UC-C2 | Customer | গাড়ির বিস্তারিত ও দাম দেখা | FR-03 |
| UC-C3 | Customer | অনলাইনে বুক ও পেমেন্ট | FR-04, FR-05 |
| UC-C4 | Customer | সাইন আপ / OTP লগইন | — |
| UC-C5 | Customer | KYC ডকুমেন্ট আপলোড | FR-09 |
| UC-C6 | Customer | বুকিং দেখা, পরিবর্তন বা বাতিল | FR-08 |
| UC-C7 | Customer | রিসিদ ডাউনলোড | FR-12 |
| UC-T1 | Tenant owner | কোম্পানি সাইন আপ ও অনবোর্ডিং | SR-01 |
| UC-T2 | Tenant owner | প্ল্যান বাছাই ও সাবস্ক্রিপশন পেমেন্ট | SR-03, SR-04 |
| UC-T3 | Tenant owner | ব্র্যান্ডিং, ডোমেইন, পেমেন্ট ক্রেডেনশিয়াল সেটআপ | SR-05, SR-06, SR-09 |
| UC-T4 | Tenant owner | স্টাফ ইনভাইট ও রোল দেওয়া | SR-07 |
| UC-T5 | Manager | গাড়ি যোগ করা ও দাম নির্ধারণ | FR-01, FR-03 |
| UC-T6 | Staff | পিকআপ ও রিটার্ন প্রসেস করা | FR-07 |
| UC-T7 | Staff | কাউন্টার বুকিং তৈরি | FR-06 |
| UC-T8 | Staff | KYC যাচাই ও ব্লকলিস্ট | FR-09 |
| UC-T9 | Manager | গাড়ি রকণাবেক্ষণে ব্লক করা | FR-10 |
| UC-T10 | Manager | রিফান্ড ও জামানত ফেরত | FR-08 |
| UC-T11 | Manager | রিপোর্ট দেখা ও এক্সপোর্ট | FR-14 |
| UC-T12 | Content editor | ওয়েবসাইট পেজ সম্পাদনা | FR-13 |
| UC-T13 | Manager | চালক অ্যাসাইন করা | FR-15 |
| UC-P1 | Platform admin | বিল বাকি টেন্যান্ট সাসপেন্ড/রিঅ্যাক্টিভেট | SR-03 |
| UC-P2 | Platform admin | প্ল্যান ও ফিচার ফ্ল্যাগ ম্যানেজ | SR-02 |
| UC-P3 | Platform admin | MRR, চার্ন, ব্যবহার দেখা | SR-08 |
| UC-P4 | Platform support | অডিট-লগড impersonation দিয়ে সাপোর্ট | SR-10 |

### UC-C3: অনলাইনে বুক ও পেমেন্ট

- **Precondition:** টেন্যান্ট active, অনলাইন পেমেন্ট কনফিগার করা, গাড়ির ক্যাটাগরিতে কমপক্ষে একটি গাড়ি খালি।
- **Main flow:**
  1. কাস্টমার গাড়ি, সার্ভিস ও extra বাছেন; সিস্টেম দাম হিসাব করে দেখায়।
  2. কাস্টমার তথ্য দেন ও শর্তে সম্মত হন।
  3. সিস্টেম একটি নির্দিষ্ট গাড়ি `HELD` অবস্থায় ১৫ মিনিট আটকে রাখে (DB constraint)।
  4. সিস্টেম পেমেন্ট গেটওয়েতে পাঠায়।
  5. গেটওয়ে webhook আসে; সিস্টেম যাচাই করে বুকিং `CONFIRMED` করে।
  6. SMS + ইমেইলে রিসিদ যায় (outbox থেকে)।
- **Alternate flows:**
  - 3a. একই সময়ে অন্য কেউ শেষ গাড়িটা নিয়ে ফেললে constraint ব্যর্থ হয় → "গাড়িটি এইমাত্র বুক হয়ে গেছে" + বিকল্প গাড়ি দেখায়।
  - 4a. ১৫ মিনিটে পেমেন্ট না হলে Celery টাস্ক বুকিং `EXPIRED` করে, গাড়ি আবার খালি।
  - 5a. পেমেন্ট ব্যর্থ হলে কাস্টমার hold-এর মেয়াদের মধ্যে আবার চেষ্টা করতে পারেন।
  - 5b. hold শেষ হওয়ার পর পেমেন্ট এলে: গাড়ি খালি থাকলে confirm, না থাকলে অটো রিফান্ড + স্টাফ অ্যালার্ট।
  - 5c. একই webhook দুবার এলে idempotency key দিয়ে দ্বিতীয়টা উপেক্ষা।
- **Postcondition:** বুকিং `CONFIRMED`, Payment `SUCCEEDED`, গাড়ির ওই সময় ব্লকড।

### UC-T5: গাড়ি যোগ ও দাম নির্ধারণ

- **Main flow:** ম্যানেজার ক্যাটাগরি বাছেন → মডেল, রেজিস্ট্রেশন, ছবি, হোম লোকেশন দেন → rate plan (দৈনিক, সাপ্তাহিক, মাসিক, কিমি সীমা) সংযুক্ত করেন → পাবলিশ।
- **Alternate:** প্ল্যানের গাড়ির সীমা পূর্ণ হলে সেভ আটকে যায়, আপগ্রেডের লিংক দেখায় (SR-02)।

### UC-T6: পিকআপ ও রিটার্ন

- **পিকআপ:** স্টাফ বুকিং খুঁজে নেন → KYC যাচাই (না হলে আটকায়) → ওডোমিটার, জ্বালানি, ছবি নেন → জামানত নিশ্চিত করেন → `PICKED_UP`।
- **রিটার্ন:** ওডোমিটার, জ্বালানি, ক্ষতি নোট → সিস্টেম অতিরিক্ত কিমি, দেরি, জ্বালানি চার্জ হিসাব করে → জামানত থেকে কেটে বাকি ফেরত → `RETURNED` → `CLOSED`।

### UC-P1: বিল বাকি টেন্যান্ট

- **Main flow:** বিলিং তারিখে ইনভয়েস → ৬ দিন পরেও অপরিশোধিত হলে `PAST_DUE` (অ্যাডমিনে ব্যানার) → ৭ দিন পর `READ_ONLY` (নতুন বুকিং বন্ধ, পুরনোগুলো চলবে) → আরও ৭ দিন পর `SUSPENDED` (পাবলিক সাইটে নোটিস)।
- **রিঅ্যাক্টিভেট:** পেমেন্ট হলেই সাথে সাথে `ACTIVE`। কোনো ধাপেই কাস্টমারের নিশ্চিত বুকিং বাতিল হয় না।

## পেজ অনুযায়ী স্পেসিফিকেশন

চারটি আলাদা অংশে মোট ৩৮টি পেজ। প্রতিটি অংশের নিজস্ব URL প্রিফিক্স আর লেআউট আছে। সব পেজ `/en/` ও `/bn/` দুই ভাষায়, ডার্ক/লাইট মোডে ও মোবাইল-প্রথম।

| অংশ | কোথায় | কার জন্য | রেন্ডারিং |
| --- | --- | --- | --- |
| A. টেন্যান্ট পাবলিক সাইট | `<slug>.renten.app` বা কাস্টম ডোমেইন | কাস্টমার | Wagtail + Django template, htmx |
| B. কাস্টমার অ্যাকাউন্ট | একই ডোমেইন, `/account/` | লগইন করা কাস্টমার | Django template, htmx |
| C. টেন্যান্ট অ্যাডমিন | একই ডোমেইন, `/manage/` | ওনার, ম্যানেজার, স্টাফ | কাস্টম ড্যাশবোর্ড (Tailwind + htmx); কনটেন্টের জন্য `/cms/` = Wagtail admin |
| D. প্ল্যাটফর্ম | `renten.app` (মার্কেটিং + সাইন আপ), `admin.renten.app` | নতুন কোম্পানি, আপনার টিম | public schema |

স্টাফের কাজের জন্য Wagtail admin না দিয়ে আলাদা `/manage/` ড্যাশবোর্ড: কাউন্টারে দ্রুত কাজ, মোবাইলে পিকআপ চেক, আর প্ল্যান-ভিত্তিক ফিচার লক Wagtail-এ ভালো বসে না।

### A. টেন্যান্ট পাবলিক সাইট

| পেজ | URL | কী থাকবে | htmx | UC |
| --- | --- | --- | --- | --- |
| হোম | `/` | StreamField ব্লক: হিরো + সার্চ, ধাপ, জনপ্রিয় গাড়ি, সুবিধা, রিভিউ, ব্লগ, CTA | ক্যাটাগরি ট্যাব | C1 |
| গাড়ির তালিকা | `/cars/` | ট্রিপ বার, ফিল্টার (ধরন, গিয়ার, আসন, দাম, সার্ভিস), সর্ট, রেজাল্ট, পেজিনেশন | ফিল্টার + URL push | C1 |
| গাড়ির বিস্তারিত | `/cars/<slug>/` | গ্যালারি, স্পেক, অন্তর্ভুক্ত, নীতিমালা, দামের সারাংশ | সার্ভিস বদলালে দাম | C2 |
| চেকআউট | `/cars/<slug>/book/` | Extra, চালকের তথ্য, পেমেন্ট মাধ্যম, hold টাইমার, সারাংশ | লাইভ সারাংশ | C3 |
| পেমেন্ট ফলাফল | `/booking/<ref>/result/` | সফল / ব্যর্থ / পেন্ডিং; পেন্ডিং হলে পোলিং | `hx-trigger="every 3s"` | C3 |
| কনফার্মেশন | `/booking/<ref>/` | রেফারেন্স, সারাংশ, পিকআপের আগে করণীয়, রিসিদ PDF | — | C7 |
| লোকেশন | `/locations/`, `/locations/<slug>/` | ঠিকানা, ম্যাপ, সময়, ওই লোকেশনের গাড়ি | — | T12 |
| ব্লগ, FAQ, আমাদের সম্পর্কে, যোগাযোগ, শর্তাবলী | Wagtail পেজ | এডিটর নিয়ন্ত্রিত কনটেন্ট | যোগাযোগ ফর্ম | T12 |
| সাইন ইন / আপ | `/account/login/` | মোবাইল + OTP (প্রধান), পাসওয়ার্ড, Google | ট্যাব | C4 |

### B. কাস্টমার অ্যাকাউন্ট

| পেজ | URL | কী থাকবে | UC |
| --- | --- | --- | --- |
| আমার বুকিং | `/account/bookings/` | আসন্ন / আগের / বাতিল ট্যাব, করণীয় ব্যানার | C6 |
| বুকিং বিস্তারিত | `/account/bookings/<ref>/` | টাইমলাইন, পেমেন্ট, পরিবর্তন/বাতিল (নীতি অনুযায়ী রিফান্ড প্রিভিউ) | C6 |
| ডকুমেন্ট | `/account/documents/` | এনআইডি, লাইসেন্স আপলোড, যাচাইয়ের অবস্থা | C5 |
| পেমেন্ট ও রিফান্ড | `/account/payments/` | লেনদেন ও রিফান্ডের অবস্থা | C6 |
| প্রোফাইল | `/account/profile/` | নাম, ফোন, ইমেইল, ভাষা, নোটিফিকেশন, অ্যাকাউন্ট মুছে ফেলা | — |

### C. টেন্যান্ট অ্যাডমিন (`/manage/`)

| পেজ | কী থাকবে | রোল | UC |
| --- | --- | --- | --- |
| ড্যাশবোর্ড | আজকের পিকআপ/রিটার্ন, ব্যস্ততার হার, এ মাসের আয়, করণীয় তালিকা | সব | T11 |
| বুকিং তালিকা | ফিল্টার (অবস্থা, তারিখ, গাড়ি, লোকেশন), সার্চ | স্টাফ+ | T7 |
| নতুন বুকিং | কাউন্টার ফর্ম: কাস্টমার খোঁজ/তৈরি, খালি গাড়ি, ক্যাশ/পেমেন্ট লিংক পাঠানো | স্টাফ+ | T7 |
| বুকিং বিস্তারিত | টাইমলাইন, পিকআপ/রিটার্ন চেক (মোবাইলে ছবি), চার্জ, রিফান্ড, চালক অ্যাসাইন | স্টাফ+ | T6, T10, T13 |
| ক্যালেন্ডার | গাড়ি × দিন গ্রিড, বুকিং ও রকণাবেক্ষণ ব্লক | স্টাফ+ | T9 |
| গাড়ি | ক্যাটাগরি, গাড়ি, ছবি, ব্লক | ম্যানেজার+ | T5, T9 |
| দাম | Rate plan, সিজন, extra, কুপন, জামানত, বাতিলের নিয়ম | ম্যানেজার+ | T5 |
| কাস্টমার | তালিকা, KYC যাচাই, ব্লকলিস্ট, ইতিহাস | স্টাফ+ | T8 |
| চালক | তালিকা, লাইসেন্স, অ্যাসাইনমেন্ট | ম্যানেজার+ | T13 |
| রিপোর্ট | আয়, ব্যস্ততা, বকেয়া, CSV | ম্যানেজার+ | T11 |
| সেটিংস | কোম্পানি তথ্য, ব্র্যান্ডিং, ডোমেইন, পেমেন্ট গেটওয়ে, SMS, স্টাফ ও রোল | ওনার | T3, T4 |
| বিলিং | বর্তমান প্ল্যান, ব্যবহার বনাম সীমা, ইনভয়েস, আপগ্রেড | ওনার | T2 |
| অডিট লগ | কে কখন কী বদলালো | ওনার | — |
| ওয়েবসাইট (`/cms/`) | Wagtail: পেজ, ব্লগ, ছবি | এডিটর+ | T12 |

### D. প্ল্যাটফর্ম

| পেজ | কী থাকবে | UC |
| --- | --- | --- |
| মার্কেটিং সাইট | ফিচার, প্রাইসিং, ডেমো, FAQ (Wagtail, public schema) | — |
| সাইন আপ উইজার্ড | ১) কোম্পানি ও সাবডোমেইন → ২) ওনার অ্যাকাউন্ট → ৩) প্রথম লোকেশন → ৪) প্রথম গাড়ি → ৫) সাইট প্রিভিউ | T1 |
| প্ল্যাটফর্ম ড্যাশবোর্ড | MRR, নতুন টেন্যান্ট, চার্ন, ট্রায়াল কনভার্শন | P3 |
| টেন্যান্ট তালিকা ও বিস্তারিত | অবস্থা, প্ল্যান, ব্যবহার, ইনভয়েস, সাসপেন্ড, impersonate | P1, P4 |
| প্ল্যান ও ফিচার ফ্ল্যাগ | প্ল্যান, সীমা, ফ্ল্যাগ টগল | P2 |

## Non-functional requirements

সংখ্যাগুলো প্রথম বছরের লক্ষ্য (২০০ টেন্যান্ট, ২০,০০০ গাড়ি) ধরে নির্ধারণ; লোড টেস্ট করে যাচাই করতে হবে।

| ID | বিষয় | লক্ষ্য |
| --- | --- | --- |
| NFR-01 | Performance | পাবলিক পেজ p95 < ৮০০ ms (TTFB < ২০০ ms), খালি গাড়ি খোঁজা p95 < ৩০০ ms, htmx partial < ২০০ ms |
| NFR-02 | Availability | মাসিক ৯৯.৫% (মাসে \~৩.৬ ঘণ্টা ডাউনটাইম), পরিকল্পিত মেইনটেন্যান্স রাত ২–৫টা |
| NFR-03 | Scalability | ২০০ টেন্যান্ট এক DB ক্লাস্টারে; বাড়লে টেন্যান্ট শার্ডিং (নিচে ADR) |
| NFR-04 | Data isolation | এক টেন্যান্টের ডেটা অন্যটি কখনো দেখবে না; প্রতিটি রিলিজে cross-tenant টেস্ট বাধ্যতামূলক |
| NFR-05 | Security | OWASP ASVS L2, গোপন তথ্য এনক্রিপ্টেড, স্টাফের জন্য 2FA |
| NFR-06 | Backup | PITR ৭ দিন, দৈনিক snapshot ৩০ দিন; RPO ≤ ৫ মিনিট, RTO ≤ ২ ঘণ্টা; একক টেন্যান্ট restore সম্ভব |
| NFR-07 | Localisation | সব UI বাংলা/ইংরেজি, টাকা লাখ পদ্ধতিতে, টাইমজোন Asia/Dhaka (টেন্যান্টে বদলানো যায়) |
| NFR-08 | Accessibility | WCAG 2.2 AA; কীবোর্ডে পুরো বুকিং সম্ভব; ৩G-তে হোম পেজ ৩ সেকেন্ডে ব্যবহারযোগ্য |
| NFR-09 | Observability | প্রতিটি লগ ও ট্রেসে `tenant_id` ও `request_id`; পেমেন্ট ব্যর্থতায় ৫ মিনিটে অ্যালার্ট |
| NFR-10 | Maintainability | সার্ভিস লেয়ারে টেস্ট কভারেজ ≥ ৮০%, মডিউলের সীমা `import-linter` দিয়ে CI-তে যাচাই |
| NFR-11 | Privacy | কাস্টমার ডকুমেন্ট private bucket-এ, স্বল্পমেয়াদি signed URL; বুকিং শেষের ১৮ মাস পর KYC ফাইল মুছে ফেলা (নীতি টেন্যান্ট বদলাতে পারে) |
| NFR-12 | Compliance | বাংলাদেশের ব্যক্তিগত ডেটা সুরক্ষা আইনের বর্তমান অবস্থা ও ডেটা লোকালাইজেশনের শর্ত আইনজীবীর সাথে যাচাই (open question) |

## আর্কিটেকচার ওভারভিউ

একটি modular monolith: একটি Django কোডবেস ওয়েব, API আর ব্যাকগ্রাউন্ড worker হিসেবে চলে, আর রিকোয়েস্টের host দেখে ঠিক করে কোন টেন্যান্টের schema ব্যবহার হবে।

> [embedded content: সিস্টেম আর্কিটেকচার · ৩ ক্লায়েন্ট, ১ কোডবেস, ডেটা ও বাইরের সেবা — see the source doc]

সব রিকোয়েস্ট একই Services স্তর দিয়ে যায়; ধীর বা বাইরের কাজ (SMS, reconciliation) worker-এ চলে, তাই ওয়েব রেসপন্স দ্রুত থাকে।

**একটি রিকোয়েস্টের পথ (গাড়ি খোঁজা):**

1. `dhaka-rent.renten.app/bn/cars/?type=suv` → Caddy TLS শেষ করে ওয়েব container-এ পাঠায়।
2. `TenantMiddleware` ডোমেইন থেকে টেন্যান্ট খুঁজে `search_path` সেট করে; টেন্যান্ট suspended হলে নোটিস পেজ।
3. `LocaleMiddleware` ভাষা `bn` ধরে।
4. View → `AvailabilityService` + `PricingEngine` → ফলাফল।
5. htmx রিকোয়েস্ট হলে শুধু `partials/car_results.html`, না হলে পুরো পেজ।

## Multi-tenancy (ADR-001)

**সিদ্ধান্ত:** এক PostgreSQL ডেটাবেসে প্রতিটি টেন্যান্টের আলাদা schema (`django-tenants`)। প্ল্যাটফর্মের ডেটা থাকবে `public` schema-তে।

**কারণ:** Wagtail-এর পেজ ট্রি, ছবি, snippet আর settings টেন্যান্ট-সচেতন নয়। Schema আলাদা হলে এগুলো কোনো বাড়তি কোড ছাড়াই আলাদা থাকে। একটা `filter(tenant=...)` ভুলে গেলে অন্য কোম্পানির ডেটা ফাঁস হওয়ার ঝুঁকিও থাকে না।

| বিকল্প | ভালো | খারাপ | সিদ্ধান্ত |
| --- | --- | --- | --- |
| Schema-per-tenant | শক্ত আলাদাকরণ; Wagtail কোনো পরিবর্তন ছাড়াই চলে; একক টেন্যান্ট এক্সপোর্ট/রিস্টোর সহজ | Migration প্রতি schema-তে চলে (মন্থর); ক্রস-টেন্যান্ট রিপোর্ট কঠিন | **গ্রহণ** |
| Shared schema + `tenant_id` + Postgres RLS | সস্তা, হাজার টেন্যান্টেও দ্রুত migration, অ্যানালিটিক্স সহজ | Wagtail-এর সব মডেলে tenant স্কোপ করতে হয়; একটা ভুলেই ডেটা ফাঁস | প্রত্যাখ্যান (আপাতত) |
| Database-per-tenant | সর্বোচ্চ আলাদাকরণ | খরচ ও অপারেশন বোঝা অনেক বেশি | শুধু Enterprise প্ল্যানে (ভবিষ্যতে) |

**টেন্যান্ট শনাক্তকরণ:** রিকোয়েস্টের host → `Domain` টেবিল → `search_path` সেট। API-তে host অথবা `X-Tenant` হেডার (মোবাইল অ্যাপের জন্য)। Celery টাস্ক সবসময় `schema_name` সাথে নিয়ে চলে (`tenant-schemas-celery`)।

**পুনর্বিবেচনার সময়:** টেন্যান্ট ১,০০০ ছাড়ালে বা migration ১০ মিনিটের বেশি লাগলে। তখন দ্বিতীয় DB ক্লাস্টারে নতুন টেন্যান্ট রাখা (sharding by tenant)। বিজনেস লজিক repository লেয়ারের পেছনে থাকায় (Code architecture অংশ) পরে shared schema-তে যেতে হলেও সার্ভিস কোড বদলাতে হবে না।

## Domain model

মূল পরিবর্তন পুরনো কোড থেকে: বুকিং হয় একটি **নির্দিষ্ট গাড়ির** (Vehicle) উপর, আর কাস্টমার বাছেন **ক্যাটাগরি** ("Toyota Noah বা সমমানের")। অবস্থা একটা `status` ফিল্ডে, `ordered`/`delivered` boolean আর নেই; টাকা সবসময় পয়সায় integer।

### public schema (প্ল্যাটফর্ম)

| মডেল | মূল ফিল্ড | নোট |
| --- | --- | --- |
| Tenant | schema\_name, name, slug, status (TRIAL/ACTIVE/PAST\_DUE/READ\_ONLY/SUSPENDED), plan, trial\_ends\_at, owner\_email | `django-tenants`-এর TenantMixin |
| Domain | domain, tenant, kind (SUBDOMAIN/CUSTOM), status, is\_primary, verify\_token, last\_checked\_at | সাবডোমেইন + কাস্টম ডোমেইন |
| Plan | code, name, price\_monthly, price\_yearly, limits (JSON), features (JSON), is\_public | সীমা কোডে নয়, ডেটায় |
| Subscription | tenant, plan, status, period\_start, period\_end, cancel\_at | এক টেন্যান্টের একটি active |
| PlatformInvoice | tenant, amount\_paisa, status, due\_at, paid\_at, gateway\_ref | টেন্যান্ট → আপনার কোম্পানি |
| UsageCounter | tenant, metric, period, value | SMS, বুকিং, স্টোরেজ |
| PlatformUser | email, role (admin/support), 2FA | টেন্যান্ট ইউজার থেকে আলাদা |
| FeatureFlag | key, default, per-plan, per-tenant override | ধীরে ধীরে ফিচার চালু |

### tenant schema (প্রতি কোম্পানি)

| Context | মডেল | মূল ফিল্ড |
| --- | --- | --- |
| accounts | User, Role, Membership | phone (ইউনিক), email, preferred\_language; Role-এ permission সেট |
| fleet | Location | name, address, geo, opening\_hours, timezone |
| fleet | VehicleCategory | name, type (sedan/suv/microbus/premium), seats, gear, fuel, bags, images |
| fleet | Vehicle | category, registration\_no, year, colour, home\_location, status (ACTIVE/IN\_SERVICE/RETIRED), odometer |
| fleet | VehicleBlock | vehicle, period (tstzrange), reason (maintenance/manual) |
| pricing | RatePlan | category, daily\_paisa, weekly\_paisa, monthly\_paisa, km\_per\_day, extra\_km\_paisa, valid\_period, priority |
| pricing | Extra | name, price\_paisa, unit (PER\_DAY/ONCE), max\_qty, stock |
| pricing | Coupon | code, kind (%/fixed), value, valid\_period, max\_uses |
| pricing | PolicySet | deposit\_paisa, cancellation\_rules (JSON), late\_fee\_paisa\_per\_hour, fuel\_policy |
| customers | Customer | user, name, phone, nid\_status, licence\_status, blacklisted |
| customers | Document | customer, kind (NID/PASSPORT/LICENCE), file, status, reviewed\_by, expires\_at |
| bookings | Booking | ref, customer, category, vehicle (hold-এর সময় অ্যাসাইন, পিকআপের আগে স্টাফ বদলাতে পারে), period (tstzrange), pickup/return location, service (SELF/CHAUFFEUR), status, price\_snapshot (JSON), hold\_expires\_at, channel (WEB/COUNTER/API) |
| bookings | BookingExtra | booking, extra, qty, unit\_price\_paisa |
| bookings | Inspection | booking, kind (PICKUP/RETURN), odometer, fuel\_level, photos, damage\_notes, by\_user |
| bookings | Charge | booking, kind (RENTAL/EXTRA/DEPOSIT/LATE/EXTRA\_KM/FUEL/DAMAGE), amount\_paisa |
| drivers | Chauffeur, Assignment | licence, status; assignment-এও tstzrange + constraint |
| payments | Payment | booking, gateway, amount\_paisa, status, gateway\_txn\_id, idempotency\_key |
| payments | Refund | payment, amount\_paisa, reason, status |
| payments | GatewayAccount | gateway, credentials (এনক্রিপ্টেড), is\_live |
| notifications | Template, Message | channel (SMS/EMAIL), language, body; পাঠানোর অবস্থা |
| core | OutboxEvent, AuditLog | ইভেন্ট প্রকাশ; কে, কী, আগে/পরে |
| cms | HomePage, LocationPage, BlogPage, FAQPage, SiteSettings | Wagtail (ব্র্যান্ডিং BrandSettings-এ) |

**কেন `price_snapshot`:** বুকিংয়ের সময়ের দাম সংরক্ষিত থাকে, তাই পরে rate plan বদলালেও পুরনো বুকিংয়ের হিসাব বদলায় না।

**Review-এ যোগ হওয়া মডেল:** tenant schema-তে `BookingAmendment` (Booking engine), `TaxRate`, `TaxProfile`, `Invoice`, `InvoiceLine`, `InvoiceSequence` (Payments → VAT); public schema-তে `ScheduledJob` (Infrastructure)। `Charge`-এ net/tax/gross ফিল্ড যোগ হয়েছে।

## Booking engine

ডাবল বুকিং আটকায় ডেটাবেস, অ্যাপ্লিকেশন নয়: একই গাড়ির প্রতি দুটি সক্রিয় বুকিংয়ের সময় ওভারল্যাপ করলে PostgreSQL insert-টাই বাতিল করে দেয়।

> [embedded content: বুকিং state machine · ৭টি অবস্থা — see the source doc]

স্ট্যাটাস বদলায় শুধু `BookingStateMachine.transition()`; অনুমোদিত নয় এমন ধাপ (যেমন EXPIRED → CONFIRMED) exception দেয়, আর প্রতিটি ধাপ অডিট লগ ও outbox ইভেন্ট লেখে।

### Availability ও hold

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE bookings_booking ADD CONSTRAINT no_overlap
  EXCLUDE USING gist (vehicle_id WITH =, buffered_period WITH &&)
  WHERE (status IN ('HELD','CONFIRMED','PICKED_UP'));
```

- `buffered_period` = বুকিংয়ের সময় + পরিষ্কার/প্রস্তুতির বাফার (টেন্যান্ট সেটিং, ডিফল্ট ২ ঘণ্টা)। Range সবসময় half-open \[start, end), তাই ১০টায় শেষ হওয়া বুকিংয়ের পরেরটা ১০টাতেই শুরু হতে পারে। `VehicleBlock` ও `Assignment`-এও একই constraint।
- খোঁজা: ক্যাটাগরির যেসব গাড়ির ওই সময়ে কোনো সক্রিয় বুকিং বা ব্লক নেই, তাদের সংখ্যা ≥ ১ হলে ক্যাটাগরি খালি। একটি `NOT EXISTS` query, GiST index দিয়ে।
- Hold: খালি গাড়িগুলোর উপর একটি একটি করে insert চেষ্টা; প্রথম সফলটাই hold। সব ব্যর্থ হলে "এইমাত্র বুক হয়ে গেছে"।
- Hold-এর মেয়াদ ১৫ মিনিট (টেন্যান্ট বদলাতে পারে)। ScheduledJob dispatcher (Infrastructure দেখুন) মেয়াদোত্তীর্ণ hold `EXPIRED` করে।
- কাউন্টার বুকিং (FR-06) একই সার্ভিস ব্যবহার করে, শুধু পেমেন্ট ধাপটা আলাদা।

### দাম হিসাব (PricingEngine)

1. সময়কাল অনুযায়ী সবচেয়ে উচ্চ অগ্রাধিকারের RatePlan বাছাই (সিজন > সাধারণ)।
2. বেস: মাসিক/সাপ্তাহিক/দৈনিক রেটের সবচেয়ে সস্তা সমন্বয়।
3. - চালক, + extra, − কুপন, + জামানত (আলাদা লাইন, আয় নয়)।
4. ফলাফল একটি immutable `Quote` অবজেক্ট, যা `price_snapshot` হিসেবে সংরক্ষিত।

প্রতিটি ধাপ একটি `PricingRule` ক্লাস (Strategy pattern)। নতুন নিয়ম (যেমন ঈদে বাড়তি দাম) যোগ করতে পুরনো কোড বদলাতে হয় না।

### বাতিলের নিয়ম

টেন্যান্ট নিজে নিয়ম ঠিক করে, যেমন `[{"hours_before": 48, "refund_pct": 100}, {"hours_before": 24, "refund_pct": 50}, {"hours_before": 0, "refund_pct": 0}]`। বাতিলের আগে কাস্টমার রিফান্ডের পরিমাণ দেখেন; জামানত সবসময় পুরো ফেরত।

### বুকিং পরিবর্তন (Amendment)

পরিবর্তন কখনো মূল বুকিং ওভাররাইট করে না: প্রতিটি পরিবর্তন একটি `BookingAmendment` রেকর্ড, নিজস্ব quote ও দামের পার্থক্য সহ। বুকিং `CONFIRMED` বা `PICKED_UP` অবস্থাতেই থাকে, তাই state machine বদলায় না।

| পরিবর্তন | কীভাবে হয় | দাম |
| --- | --- | --- |
| ফেরতের সময় বাড়ানো | একই গাড়িতে নতুন period দিয়ে UPDATE; constraint ওভারল্যাপ ধরলে বিকল্প গাড়ি প্রস্তাব | অতিরিক্ত দিনগুলো বর্তমান rate plan-এ; আগের দিনগুলো পুরনো snapshot-এ |
| সময় কমানো | নতুন period; মুক্ত সময় অন্যদের জন্য খালি | বাতিল নীতি অনুযায়ী আংশিক রিফান্ড |
| গাড়ি বদল (একই ক্যাটাগরি) | স্টাফ বা সিস্টেম (রকণাবেক্ষণ) | অপরিবর্তিত |
| ক্যাটাগরি আপগ্রেড | নতুন গাড়িতে hold → পেমেন্ট → পুরনোটা ছাড়া | বাকি দিনের পার্থক্য |
| Extra যোগ/বাদ | নতুন BookingExtra লাইন | বাকি দিন অনুযায়ী |

বুকিংয়ের মোট দাম = মূল snapshot + সব amendment-এর পার্থক্য। পার্থক্য ধনাত্মক হলে পেমেন্ট লিংক (পরিবর্তন পেমেন্ট না হওয়া পর্যন্ত `PENDING`, পুরনো বুকিং অক্ষত), ঋণাত্মক হলে রিফান্ড বা ক্রেডিট নোট। একই গাড়িতে দুটি অপেক্ষমাণ পরিবর্তন একসাথে না হওয়ার জন্য বুকিং রো-তে `select_for_update()`।

## Payments ও বিলিং

দুটি আলাদা টাকার প্রবাহ: কাস্টমার → টেন্যান্ট (ভাড়া) আর টেন্যান্ট → আপনার কোম্পানি (সাবস্ক্রিপশন)। একই gateway কোড দুটোতেই ব্যবহার হয়, কিন্তু ক্রেডেনশিয়াল আলাদা।

### কাস্টমার → টেন্যান্ট

- **টাকা সরাসরি টেন্যান্টের মার্চেন্ট অ্যাকাউন্টে যায়** (SR-06)। আপনি payment aggregator হন না, তাই বাংলাদেশ ব্যাংকের PSP লাইসেন্সের ঝামেলা এড়ানো যায়।
- ক্রেডেনশিয়াল `GatewayAccount`-এ envelope encryption (টেন্যান্ট-ভিত্তিক data key, KMS-এর master key)। অ্যাডমিন UI-তে শুধু শেষ ৪ অক্ষর দেখায়।
- গেটওয়ে কনফিগার না থাকলে শুধু "কাউন্টারে পরিশোধ" মোড চালু থাকে।

### Gateway abstraction

```python
class Checkout(Protocol):
    code: str
    def create_checkout(self, payment: Payment, return_urls: ReturnUrls) -> CheckoutSession: ...
    def verify_callback(self, request: HttpRequest) -> GatewayEvent: ...
    def query_status(self, gateway_txn_id: str) -> GatewayStatus: ...

class Refundable(Protocol):
    def refund(self, payment: Payment, amount_paisa: int) -> RefundResult: ...

class Tokenizable(Protocol):          # bKash agreement, Stripe customer
    def charge_saved(self, token: str, amount_paisa: int) -> GatewayStatus: ...

GATEWAYS: dict[str, type[Checkout]] = registry  # sslcommerz, bkash, nagad, stripe
```

নতুন গেটওয়ে = একটি নতুন ক্লাস + registry-তে এক লাইন; বুকিং কোড অপরিবর্তিত (Open/Closed)।

### Webhook ও নির্ভরযোগ্যতা

1. Webhook URL-এ টেন্যান্ট ও payment ID থাকে: `/payments/webhook/<gateway>/<payment_uuid>/`।
2. স্বাক্ষর/হ্যাশ যাচাই + গেটওয়ের validation API দিয়ে পুনরায় নিশ্চিত করা (কখনো শুধু redirect-এর উপর ভরসা নয়)।
3. `idempotency_key` = gateway + txn\_id; একই ইভেন্ট দ্বিতীয়বার এলে no-op।
4. একই DB transaction-এ: Payment `SUCCEEDED` + Booking `CONFIRMED` + `OutboxEvent(BookingConfirmed)`।
5. Outbox relay (Celery) ইভেন্ট পড়ে SMS, ইমেইল, অডিট, ওয়েবহুক পাঠায়; ব্যর্থ হলে exponential backoff।
6. Reconciliation জব: প্রতি ১০ মিনিটে `PENDING` পেমেন্টগুলোর `query_status`; webhook হারালেও বুকিং আটকায় না।

> [embedded content: অনলাইন বুকিং ও পেমেন্টের sequence · ১১টি ধাপ — see the source doc]

৫ ও ৬ ধাপের redirect কখনো পেমেন্টের প্রমাণ নয়; শুধু ৭–৮ ধাপের যাচাই হওয়া webhook-ই বুকিং নিশ্চিত করে। সব বাইরের কাজ (১১) transaction-এর বাইরে, outbox থেকে।

### টেন্যান্ট → প্ল্যাটফর্ম (সাবস্ক্রিপশন)

- আপনার নিজস্ব SSLCommerz/bKash মার্চেন্ট অ্যাকাউন্ট। বাংলাদেশে কার্ড অটো-রিনিউ সীমিত, তাই v1-এ প্রতি মাসে ইনভয়েস + পেমেন্ট লিংক (SMS ও ইমেইলে), বার্ষিক প্ল্যানে ছাড়। bKash tokenized অটো-ডেবিট v2-এ।
- আন্তর্জাতিক টেন্যান্টের জন্য Stripe Billing (অটো রিনিউ)।
- বিলিং লজিক `BillingProvider` ইন্টারফেসের পেছনে: `ManualInvoiceProvider` (বাংলাদেশ) ও `StripeBillingProvider`।

### VAT ও আইনি ইনভয়েস

ট্যাক্স নিয়ম কোডে লেখা হয় না, ডেটায় থাকে, আর ইস্যু করা ইনভয়েস কখনো বদলায় না। সংশোধন মানে নতুন ক্রেডিট নোট। বাংলাদেশে গাড়ি ভাড়া ও সফটওয়্যার সাবস্ক্রিপশনের সঠিক VAT হার ও ইনভয়েসের আইনি ফরম্যাট হিসাবরক্ষকের সাথে যাচাই করতে হবে (open question)।

| মডেল | মূল ফিল্ড | নিয়ম |
| --- | --- | --- |
| TaxRate | code, name, rate\_bp (basis point), inclusive, valid\_period | হার বদলালে নতুন রো, পুরনোটার valid\_period শেষ |
| TaxProfile | tenant BIN/VAT reg. no., legal name, address, default TaxRate | টেন্যান্ট সেটিংসে; VAT-নিবন্ধিত না হলে শূন্য হার |
| Charge (বর্ধিত) | + tax\_rate, net\_paisa, tax\_paisa, gross\_paisa | প্রতি লাইনে ট্যাক্স হিসাব, রাউন্ডিং লাইনে |
| Invoice | number, series, kind (INVOICE/CREDIT\_NOTE), booking, issued\_at, buyer snapshot, seller snapshot, totals, pdf | ইস্যুর পর read-only (DB trigger + মডেল guard) |
| InvoiceLine | invoice, description, qty, unit\_net, tax\_rate, tax, gross | Charge থেকে কপি, রেফারেন্স নয় |
| InvoiceSequence | series, next\_value | `select_for_update()` দিয়ে ফাঁকহীন ধারাবাহিক নম্বর |

- নম্বর ফরম্যাট টেন্যান্ট ঠিক করে (যেমন `DR-2026-000123`); প্রতি অর্থবছরে নতুন series সম্ভব। PostgreSQL sequence ব্যবহার নয়, কারণ rollback-এ ফাঁক তৈরি করে।
- ইনভয়েস তৈরি হয় `BookingConfirmed` (অগ্রিম) ও `BookingClosed` (চূড়ান্ত, অতিরিক্ত চার্জ সহ) ইভেন্টে। জামানত আয় নয়, তাই ইনভয়েসে ট্যাক্সযোগ্য লাইন হিসেবে থাকে না, আলাদা রসিদ।
- ইনভয়েস ফরম্যাট `InvoiceRenderer` ইন্টারফেসের পেছনে (বাংলাদেশি ফরম্যাট, সাধারণ আন্তর্জাতিক ফরম্যাট), তাই আইন বদলালে শুধু নতুন renderer লাগে।
- প্ল্যাটফর্মের সাবস্ক্রিপশন ইনভয়েস (`PlatformInvoice`) একই নিয়ম মানে, public schema-তে আপনার কোম্পানির TaxProfile দিয়ে।

## Code architecture ও SOLID

প্রতিটি Django app একটি bounded context, আর প্রতিটির ভেতরে চারটি স্তর। View কখনো ORM বা gateway সরাসরি ডাকে না, শুধু service-কে ডাকে।

### স্তর

| স্তর | ফাইল | দায়িত্ব | যা করবে না |
| --- | --- | --- | --- |
| Interface | `views.py`, `api/`, `forms.py`, `templates/` | HTTP/htmx ইনপুট যাচাই, service ডাকা, রেসপন্স রেন্ডার | বিজনেস নিয়ম, ORM query |
| Application (service) | `services.py` | একটি use case = একটি ফাংশন/ক্লাস; transaction সীমা; outbox ইভেন্ট | HTML, request অবজেক্ট |
| Domain | `domain/` (dataclass, enum, নিয়ম) | দাম হিসাব, state transition, বাতিল নীতি; framework-মুক্ত, দ্রুত unit test | Django import |
| Infrastructure | `models.py`, `repositories.py`, `adapters/` | ORM, gateway, SMS, storage | বিজনেস সিদ্ধান্ত |

### মডিউল কাঠামো

```text
renten/
├── config/                 # settings (base/dev/prod), urls_public.py, urls_tenant.py
├── platform/               # SHARED_APPS: tenants, plans, subscriptions, billing, platform_admin, signup
│   ├── tenants/
│   ├── billing/            # BillingProvider + PlatformInvoice
│   └── entitlements/       # প্ল্যান সীমা ও ফিচার ফ্ল্যাগ
├── rental/                 # TENANT_APPS
│   ├── fleet/              # Location, VehicleCategory, Vehicle, VehicleBlock
│   ├── pricing/            # RatePlan, Extra, Coupon, PolicySet, PricingEngine
│   ├── customers/          # Customer, Document (KYC)
│   ├── bookings/           # Booking, Inspection, Charge, state machine
│   ├── drivers/
│   ├── payments/           # Payment, Refund, GatewayAccount, adapters/
│   ├── notifications/      # Template, Message, adapters/ (SMS, email)
│   ├── reports/
│   ├── cms/                # Wagtail pages, blocks, BrandSettings
│   └── manage/             # /manage/ ড্যাশবোর্ডের view (শুধু service ডাকে)
├── shared/                 # kernel: Money, DateRange, outbox, audit, i18n (bn filters), permissions
├── api/                    # DRF v1: শুধু serializer + service ডাকা
└── templates/, static/     # বর্তমান Tailwind + htmx UI
```

মডিউলের নিয়ম (CI-তে `import-linter` দিয়ে যাচাই):

- `rental.*` থেকে `platform.*` ইমপোর্ট নিষেধ, শুধু `platform.entitlements`-এর পাবলিক ফাংশন ছাড়া।
- এক context অন্যটির `models` সরাসরি ছুঁতে পারবে না; শুধু তার `services` বা ইভেন্ট।
- `domain/` ফোল্ডারে Django ইমপোর্ট নিষেধ।

### SOLID কোথায় কীভাবে

| নীতি | এই সিস্টেমে |
| --- | --- |
| **S** — Single responsibility | `PricingEngine` শুধু দাম বের করে; `AvailabilityService` শুধু খালি গাড়ি; `BookingService` দুটোকে জোড়া লাগায়। পুরনো `BookingView.form_valid`-এর সব কাজ এক জায়গায় থাকার সমস্যা এভাবে মেটে। |
| **O** — Open/closed | নতুন gateway, SMS প্রোভাইডার, pricing rule, notification channel = নতুন ক্লাস + registry; পুরনো কোড অপরিবর্তিত। |
| **L** — Liskov substitution | সব `PaymentGateway` একই contract test suite পাস করে (ব্যর্থতায় একই exception, একই স্ট্যাটাস ম্যাপিং)। টেস্টে `FakeGateway` আসল গেটওয়ের জায়গা নিতে পারে। |
| **I** — Interface segregation | Gateway-এর ছোট ছোট Protocol: `Checkout`, `Refundable`, `Tokenizable`। রিফান্ড API নেই এমন গেটওয়েকে ফাঁকা `refund()` লিখতে হয় না; UI অটো "ম্যানুয়াল রিফান্ড" দেখায়। |
| **D** — Dependency inversion | Service কনস্ট্রাক্টরে interface নেয় (`BookingRepository`, `PaymentGateway`, `Notifier`, `Clock`); আসল ইমপ্লিমেন্টেশন `shared/container.py`-এ জোড়া লাগে। |

### উদাহরণ: BookingService

```python
@dataclass(frozen=True)
class HoldRequest:
    category_id: int
    period: DateRange          # half-open [start, end)
    service: ServiceKind
    extras: tuple[ExtraLine, ...]
    customer_id: int
    coupon: str | None = None

class BookingService:
    def __init__(self, repo: BookingRepository, availability: AvailabilityService,
                 pricing: PricingEngine, entitlements: Entitlements, clock: Clock):
        ...

    @transaction.atomic
    def hold(self, req: HoldRequest) -> Booking:
        self.entitlements.require("bookings_per_month")       # প্ল্যান সীমা
        quote = self.pricing.quote(req)                         # বিশুদ্ধ domain হিসাব
        for vehicle_id in self.availability.free_vehicles(req.category_id, req.period):
            try:
                # savepoint: PostgreSQL-এ একটি ব্যর্থ INSERT পুরো transaction নষ্ট করে;
                # নিজস্ব atomic ব্লক ছাড়া পরের গাড়ির চেষ্টা InternalError দেবে
                with transaction.atomic():
                    return self.repo.create_held(req, vehicle_id, quote,
                                                 expires_at=self.clock.now() + HOLD_TTL)
            except OverlapError:                                # DB constraint রেস হারলে
                continue
        raise NoVehicleAvailable(req.category_id, req.period)
```

### Extension points

| যোগ করতে চাইলে | যা লিখবেন | যেখানে নিবন্ধন |
| --- | --- | --- |
| নতুন পেমেন্ট গেটওয়ে | `PaymentGateway` ইমপ্লিমেন্টেশন + contract test | `payments/adapters/__init__.py` registry |
| নতুন SMS প্রোভাইডার | `SmsSender` | `notifications/adapters/` |
| নতুন দামের নিয়ম | `PricingRule` | `pricing/rules/`, ক্রম `priority` দিয়ে |
| নতুন হোমপেজ সেকশন | Wagtail `StructBlock` + টেমপ্লেট | `cms/blocks.py` |
| নতুন প্ল্যান ফিচার | `FeatureFlag` রো + `@requires_feature("...")` | DB, কোড ডিপ্লয় ছাড়াই |
| বাইরের সিস্টেমে ইভেন্ট | Outbox ইভেন্টের সাবস্ক্রাইবার বা টেন্যান্ট ওয়েবহুক | `shared/outbox/handlers.py` |
| নতুন ভাষা | `.po` ফাইল + `LANGUAGES` | `locale/` |

### ইভেন্ট contract ও versioning

প্রতিটি domain ইভেন্ট একটি পাবলিক contract: নামে ভার্সন, স্কিমা কোডে, আর পুরনো ভার্সন সাবস্ক্রাইবার থাকা পর্যন্ত চলতে থাকে।

```python
@event("booking.confirmed", version=1)
@dataclass(frozen=True)
class BookingConfirmedV1:
    event_id: UUID          # idempotency, গ্রাহক দ্বিতীয়বার পেলে উপেক্ষা করে
    occurred_at: datetime
    tenant: str
    booking_ref: str
    period_start: datetime
    period_end: datetime
    total_paisa: int
```

- **যোগ করা = নিরাপদ:** নতুন optional ফিল্ড একই ভার্সনে যোগ করা যায়। ফিল্ড মোছা, নাম বা অর্থ বদল = নতুন ভার্সন (`booking.confirmed.v2`)।
- **দুই ভার্সন একসাথে:** outbox উভয় ভার্সন প্রকাশ করে; টেন্যান্টের ওয়েবহুক সাবস্ক্রিপশনে ভার্সন লেখা থাকে। পুরনো ভার্সন ১৮০ দিন নোটিশ দিয়ে বন্ধ।
- **Contract test:** প্রতিটি ইভেন্টের JSON Schema রিপোতে কমিট করা; CI পুরনো স্কিমার সাথে মিলিয়ে breaking change ধরলে বিল্ড ফেইল করে।
- **ওয়েবহুক ডেলিভারি:** HMAC স্বাক্ষর (`X-Renten-Signature`), at-least-once, ২৪ ঘণ্টা পর্যন্ত backoff, ডেলিভারি লগ টেন্যান্ট অ্যাডমিনে দেখা যায়।
- একই নিয়ম REST API-তে: ফিল্ড যোগ = একই ভার্সন, ব্রেকিং = `/api/v2/`।

### কোডিং নিয়ম

- টাকা সবসময় `Money(paisa: int)`, কখনো float নয়। সময় সবসময় timezone-aware।
- সব মডেলে UUID পাবলিক ID; URL-এ কখনো sequential PK নয়।
- প্রতিটি service পাবলিক মেথডের unit test; repository-র integration test আসল PostgreSQL-এ (constraint যাচাইয়ের জন্য)।
- টুল: ruff, mypy (strict, `domain/` ও `services`), pytest, pre-commit।

## API, frontend ও theming

ওয়েবসাইট server-rendered (Django template + Tailwind v4 + htmx), মোবাইল অ্যাপ ও ইন্টিগ্রেশনের জন্য DRF API; দুটোই একই service ডাকে, তাই বিজনেস লজিক এক জায়গায়।

### Frontend

- বর্তমান UI কিট (`renten.zip`) ভিত্তি: পেজ + `partials/`; htmx রিকোয়েস্টে partial ফেরত (`HX-Request` হেডার, `django-htmx`)।
- কম্পোনেন্ট: `{% include %}` + `django-cotton` বা template partial; কার্ড, বাটন, ফিল্ড এক জায়গায়।
- JavaScript ন্যূনতম: theme টগল, ছোট ইন্টারঅ্যাকশনের জন্য Alpine.js (দরকার হলে)। JS ছাড়াও বুকিং কাজ করে (progressive enhancement)।
- `/manage/` ড্যাশবোর্ড একই design token ব্যবহার করে; মোবাইলে পিকআপ চেকে ক্যামেরা থেকে সরাসরি ছবি (`<input capture>`)।

### টেন্যান্ট theming

বর্তমান CSS ইতিমধ্যে semantic token-এ চলে (`--accent`, `--hero` ইত্যাদি)। প্রতিটি টেন্যান্টের `BrandSettings` থেকে `base.html`-এ একটি ছোট `<style>` ব্লক ওই token-গুলো ওভাররাইড করে। এতে সব টেন্যান্ট একই কমপাইল্ড CSS (এক CDN ক্যাশ) ব্যবহার করে, ডার্ক মোডও ঠিক থাকে। অ্যাকসেন্ট রঙ সেভের সময় কনট্রাস্ট যাচাই (≥ ৪.৫:১); না মিললে সবচেয়ে কাছাকাছি পাসকরা শেড প্রস্তাব করে। Pro প্ল্যানে একাধিক হোমপেজ লেআউট (template variant)।

### i18n

- `i18n_patterns` (`/en/`, `/bn/`), টেন্যান্ট ঠিক করে ডিফল্ট ভাষা কোনটি।
- UI লেখা: gettext `.po` (কোডের সাথে আসে)। টেন্যান্টের কনটেন্ট (গাড়ির বিবরণ, পেজ): `wagtail-localize` ও মডেলে `django-modeltranslation` (ফিল্ড `name_bn`, `name_en`)।
- SMS টেমপ্লেট কাস্টমারের `preferred_language` অনুযায়ী; বাংলা SMS ইউনিকোড, তাই ১৭০ অক্ষরের বদলে ৬০–৭০ অক্ষরে এক সেগমেন্ট; খরচের হিসাবে ধরতে হবে।

### API (DRF, `/api/v1/`)

| Endpoint | কাজ | Auth |
| --- | --- | --- |
| `GET /availability/` | তারিখ + লোকেশন দিয়ে খালি ক্যাটাগরি ও দাম | পাবলিক, rate-limited |
| `POST /quotes/` | দামের সারাংশ | পাবলিক |
| `POST /bookings/` | hold তৈরি (`Idempotency-Key` হেডার বাধ্যতামূলক) | কাস্টমার JWT |
| `POST /bookings/{id}/pay/` | পেমেন্ট সেশন | কাস্টমার |
| `GET /me/bookings/` | নিজের বুকিং | কাস্টমার |
| `/manage/*` | ফ্লিট, বুকিং, কাস্টমার CRUD | স্টাফ JWT বা API key (Pro) |

নিয়ম: OpenAPI স্কিমা `drf-spectacular` দিয়ে অটো; ব্রেকিং পরিবর্তন শুধু `/api/v2/`-এ; cursor pagination; এরর ফরম্যাট RFC 9457 (problem+json)।

## Infrastructure ও deployment

v1 চলবে একটি ছোট, বোরিং স্ট্যাকে: Docker container, managed PostgreSQL, Redis, আর S3-compatible storage। Kubernetes লাগবে না যতক্ষণ না এক সার্ভার ক্লাস যথেষ্ট না হয়।

| কম্পোনেন্ট | টুল | নোট |
| --- | --- | --- |
| Edge / TLS | Caddy (on-demand TLS) বা Cloudflare for SaaS | কাস্টম ডোমেইনে অটো সার্টিফিকেট; `ask` এন্ডপয়েন্ট যাচাই করে ডোমেইন আসলে কোনো টেন্যান্টের কিনা |
| Web | gunicorn + uvicorn workers (Django ASGI), ২+ container | stateless, সেশন Redis-এ |
| Worker | Celery worker + beat (আলাদা queue: `critical` পেমেন্ট/hold, `default`, `bulk` SMS/রিপোর্ট) | ক্রিটিকাল কাজ বাল্ক কাজের পেছনে আটকায় না |
| Database | Managed PostgreSQL 17+ (primary + read replica রিপোর্টের জন্য), PgBouncer | PITR চালু |
| Cache / broker | Redis | ক্যাশ key-তে schema প্রিফিক্স (`django-tenants` cache key func) |
| Storage | S3-compatible (পাবলিক মিডিয়া bucket + private KYC bucket) | path: `<schema>/...`; KYC শুধু signed URL |
| CDN | Cloudflare / BunnyCDN | static + ছবি; Wagtail rendition |
| Email / SMS | লোকাল SMS গেটওয়ে (adapter), SES/Postmark | টেন্যান্ট নিজস্ব sender ID (Pro) |
| Observability | Sentry, OpenTelemetry → Grafana (Loki + Prometheus), uptime monitor | সব সিগন্যালে `tenant` ট্যাগ |

### হোস্টিং অবস্থান

বাংলাদেশি কাস্টমারের জন্য সিঙ্গাপুর বা মুম্বাই রিজিওন (কম latency, ম্যানেজড সার্ভিস)। দেশের ভেতরে ডেটা রাখার আইনি বাধ্যবাধকতা প্রযোজ্য হলে লোকাল ক্লাউডে সরানো যায়, কারণ সবকিছু container-এ (নিচে Risks দেখুন)।

### CI/CD

1. PR: ruff, mypy, pytest (PostgreSQL service সহ), import-linter, cross-tenant isolation টেস্ট।
2. main-এ merge: image build → staging-এ ডিপ্লয় → smoke test।
3. Production: `migrate_schemas --shared` → তারপর tenant schema migration (সমান্তরালে, `--executor=multiprocessing`) → rolling deploy।
4. Migration সবসময় backward-compatible (expand → deploy → contract), যাতে পুরনো ও নতুন কোড একসাথে চলতে পারে।

### নতুন টেন্যান্ট provisioning

সাইন আপ → Tenant + Domain রো → Celery টাস্কে schema তৈরি ও migration → ডিফল্ট ডেটা seed (ভূমিকা, SMS টেমপ্লেট, Wagtail হোমপেজ, নীতি) → ওনারকে ইমেইল। অপেক্ষা কমাতে আগে থেকে তৈরি করা কয়েকটি খালি schema-র pool রাখা যায়। লক্ষ্য: সাইন আপ থেকে ড্যাশবোর্ড ৩০ সেকেন্ডের মধ্যে।

### Periodic job, টেন্যান্ট বাড়লেও দ্রুত

প্রতি মিনিটে সব schema ঘুরে hold খোঁজা ২০০ টেন্যান্টে চলে, ২,০০০-তে চলবে না। তাই সময়-নির্ভর কাজ public schema-র একটি ছোট টেবিলে নিবন্ধিত হয়, আর শুধু যেগুলোর সময় হয়েছে সেগুলো চলে।

```text
ScheduledJob(public): id, tenant_schema, kind, ref_id, run_at, status, attempts
INDEX (status, run_at)
```

- Hold তৈরির সময়ই একই transaction-এ `ScheduledJob(kind="expire_hold", run_at=hold_expires_at)`। পেমেন্ট হলে job `CANCELLED`।
- Dispatcher প্রতি ১০ সেকেন্ডে `SELECT ... WHERE status='DUE' AND run_at <= now() FOR UPDATE SKIP LOCKED LIMIT 500`, প্রতিটিকে সঠিক schema-তে Celery টাস্ক হিসেবে পাঠায়। একাধিক dispatcher চললেও একই job দুবার নেয় না।
- একই কাঠামোয়: DNS যাচাই, পেমেন্ট reconciliation, পিকআপ রিমাইন্ডার, ইনভয়েস তাগাদা। নতুন সময়-নির্ভর ফিচার = নতুন `kind` + handler, scheduler কোড অপরিবর্তিত।
- সুরক্ষা জাল: বিরল একটি nightly sweep সব schema-তে মেয়াদোত্তীর্ণ hold খোঁজে, যদি কোনো job হারিয়ে যায়।

## কাস্টম ডোমেইন lifecycle

প্রতিটি টেন্যান্ট সাইন আপেই `<slug>.renten.app` পায়; Growth/Pro-তে কাস্টম ডোমেইন যাচাই হলে সেটাই primary হয়। সাবডোমেইন কখনো মুছে যায় না, তাই ডাউনগ্রেড, বকেয়া বা DNS ভুলে সাইট বন্ধ হয় না।

> [embedded content: কাস্টম ডোমেইন lifecycle · ৬টি অবস্থা, ১টি যাচাই — see the source doc]

FAILED থেকে টেন্যান্ট DNS ঠিক করে আবার যাচাই চালাতে পারে; REVERTED ডোমেইন আপগ্রেড বা পেমেন্টের পর আবার যাচাই হয়ে ACTIVE হয়।

### টেন্যান্টকে দেখানো DNS নির্দেশনা

উদাহরণ: টেন্যান্ট `dhaka-rent`, ডোমেইন `rentacar-dhaka.com`। `/manage/` সেটিংসে এই টেবিল কপি বাটন সহ দেখাবে।

| উদ্দেশ্য | Type | Name | Value |
| --- | --- | --- | --- |
| মালিকানা প্রমাণ | TXT | `_renten-verify` | `rv=<verify_token>` (টেন্যান্টের জন্য ইউনিক) |
| সাইট (www) | CNAME | `www` | `dhaka-rent.renten.app` |
| মূল ডোমেইন | A | `@` | প্ল্যাটফর্মের স্থির IP (সেখানে Caddy `www`-এ 301 করে) |

মূল ডোমেইনে CNAME রাখা যায় না, তাই A রেকর্ড। ডোমেইন Cloudflare-এ থাকলে CNAME flattening-ও চলে।

### যাচাই ও TLS

1. ডোমেইন যোগ → `Domain(kind=CUSTOM, status=PENDING_DNS, verify_token=<র্যান্ডম>)`। `domain` ফিল্ড পুরো প্ল্যাটফর্মে unique।
2. Celery প্রতি ৫ মিনিটে দুটোই যাচাই করে: TXT মিলছে কিনা (মালিকানা) আর CNAME/A আমাদের দিকে কিনা (ট্রাফিক)। ৭২ ঘণ্টায় না হলে `FAILED` + ইমেইল।
3. দুটো মিললে `VERIFIED`। প্রথম HTTPS রিকোয়েস্টে Caddy সার্টিফিকেট চায়, তার আগে `ask` endpoint জিজ্ঞেস করে: শুধু `VERIFIED`/`ACTIVE` ডোমেইনে 200, বাকিসব 404। এতে কেউ অচেনা ডোমেইন পয়েন্ট করে Let's Encrypt-এর rate limit শেষ করতে পারে না।
4. সার্টিফিকেট সফল হলে `ACTIVE` + `is_primary=True`; সাবডোমেইনের `is_primary=False`।
5. দৈনিক health check: DNS অন্যত্র গেলে ৬ ঘণ্টা পরপর তিনবার ব্যর্থ হলে `REVERTED` ও অ্যাডমিনে ব্যানার।

**Wagtail Site সিঙ্ক:** Wagtail পেজ খোঁজে host দিয়ে `Site` রেকর্ড মিলিয়ে। তাই প্রতিটি টেন্যান্ট schema-তে একটিই `Site`, `is_default_site=True`, যাতে যেকোনো যাচাই করা host-এ হোমপেজ আসে। `Domain` primary বদলালে একটি handler ওই schema-র `Site.hostname` আপডেট করে, যাতে Wagtail-এর তৈরি absolute URL, sitemap ও preview সঠিক ডোমেইনে যায়। Provisioning-এর সময়ই এই Site তৈরি হয় (ডিফল্ট seed-এর অংশ)।

```caddyfile
{
    on_demand_tls {
        ask http://web:8000/internal/tls-allowed/
    }
}
https:// {
    tls { on_demand }
    reverse_proxy web:8000
}
```

### Routing, SEO ও নিরাপত্তা

- **Primary ছাড়া সব host → 301:** `PrimaryDomainMiddleware` primary ডোমেইন ছাড়া অন্য host-এর GET রিকোয়েস্টকে একই path সহ primary-তে 301 করে। `<link rel="canonical">` ও sitemap সবসময় primary ডোমেইনে।
- **Host যাচাই:** `ALLOWED_HOSTS = ['*']` রাখলেও টেন্যান্ট middleware `Domain` টেবিলে না পাওয়া host-কে 404 দেয়। `CSRF_TRUSTED_ORIGINS` একই টেবিল থেকে ডাইনামিক যাচাই (কাস্টম CSRF failure check)।
- **কুকি host-only:** `SESSION_COOKIE_DOMAIN = None`; কখনো `.renten.app` নয়। ডোমেইন বদলালে কাস্টমারকে আবার লগইন করতে হয়, এটা গ্রহণযোগ্য।
- **পেমেন্ট webhook স্থির URL-এ:** `hooks.renten.app/<tenant>/<gateway>/...`; ডোমেইন বদলালেও গেটওয়ে কনফিগ বদলাতে হয় না। কাস্টমারের return URL পেমেন্ট শুরুর সময়ের primary ডোমেইন থেকে তৈরি হয়।
- **সংরক্ষিত slug:** `www`, `admin`, `api`, `app`, `hooks`, `mail`, `help`, `status`, `cdn` আর আপত্তিকর শব্দের তালিকা; slug বদলানো বছরে একবার, পুরনো slug ৯০ দিন redirect করে।

### Edge cases

| পরিস্থিতি | আচরণ |
| --- | --- |
| একই ডোমেইন অন্য টেন্যান্ট যোগ করতে চায় | unique constraint আটকায়; আগেরটা FAILED/মুছে ফেলা হলে নতুন TXT যাচাইয়ে হস্তান্তর |
| টেন্যান্ট Starter-এ ডাউনগ্রেড | `REVERTED`, সাবডোমেইন primary; কাস্টম ডোমেইনের রিকোয়েস্ট সাবডোমেইনে 301 |
| টেন্যান্ট SUSPENDED | সব ডোমেইনে একই নোটিস পেজ; সার্টিফিকেট থাকে, তাই পেমেন্ট হলে সাথে সাথে ফিরে আসে |
| ডোমেইন রেজিস্ট্রেশন মেয়াদোত্তীর্ণ | health check ব্যর্থ → `REVERTED` + মালিককে ইমেইল/SMS |
| একাধিক কাস্টম ডোমেইন | Pro-তে সর্বোচ্চ ৩টি; একটি primary, বাকিগুলো তাতে 301 |

## Security ও RBAC

পুরনো repo-তে `SECRET_KEY` ও `db.sqlite3` public-এ কমিট হয়েছিল; নতুন সিস্টেমে সব গোপন তথ্য environment বা secret manager-এ, আর CI-তে secret scanning (`gitleaks`)।

### Permission matrix

| Permission | Owner | Manager | Staff | Editor | Chauffeur |
| --- | --- | --- | --- | --- | --- |
| বুকিং দেখা/তৈরি | ✓ | ✓ | ✓ | — | নিজের |
| পিকআপ/রিটার্ন | ✓ | ✓ | ✓ | — | — |
| রিফান্ড | ✓ | ✓ (সীমা পর্যন্ত) | — | — | — |
| গাড়ি ও দাম | ✓ | ✓ | — | — | — |
| KYC যাচাই | ✓ | ✓ | ✓ | — | — |
| রিপোর্ট | ✓ | ✓ | — | — | — |
| ওয়েবসাইট কনটেন্ট | ✓ | ✓ | — | ✓ | — |
| পেমেন্ট ক্রেডেনশিয়াল, ডোমেইন, বিলিং, স্টাফ | ✓ | — | — | — | — |

ভূমিকাগুলো ডেটা (`Role` → permission সেট), তাই Pro প্ল্যানে টেন্যান্ট নিজে কাস্টম রোল বানাতে পারবে। প্রতিটি service মেথড শুরুতে `authorize(actor, "bookings.refund")` ডাকে, view-এ নয়, যাতে API ও ওয়েব একই নিয়ম মানে।

### নিয়ন্ত্রণ

- **আলাদাকরণ:** schema-per-tenant + প্রতিটি রিকোয়েস্টে সেশনের ইউজার ওই টেন্যান্টের কিনা যাচাই; কুকি ডোমেইন-ভিত্তিক, কখনো `.renten.app`-এ শেয়ার্ড নয়।
- **Auth:** কাস্টমারের জন্য মোবাইল OTP (৪ বার ভুলে ১৫ মিনিট লক), স্টাফ ও প্ল্যাটফর্ম অ্যাডমিনের জন্য TOTP 2FA বাধ্যতামূলক।
- **Rate limit:** OTP, লগইন, availability API, webhook (Redis, IP + টেন্যান্ট)।
- **ডেটা:** গেটওয়ে ক্রেডেনশিয়াল ও এনআইডি নম্বর ফিল্ড-লেভেলে এনক্রিপ্টেড; KYC ফাইল private bucket-এ, ১৫ মিনিটের signed URL।
- **আপলোড:** MIME ও আকার যাচাই, ছবি রি-এনকোড (EXIF মুছে), এক ফাইল সর্বোচ্চ ১০ MB।
- **Impersonation:** শুধু প্ল্যাটফর্ম support, কারণ লিখতে হয়, টেন্যান্টের অডিট লগে দেখা যায়, ৩০ মিনিটে শেষ।
- **Headers:** CSP (htmx-এর জন্য nonce), HSTS, `SameSite=Lax` কুকি, CSRF (htmx-এ `X-CSRFToken`)।
- **নির্ভরতা:** Dependabot + `pip-audit`, বছরে একবার বাইরের pentest (প্রথম পেইড টেন্যান্টের আগে)।

## Plans ও limits

তিনটি প্ল্যান, মূলত গাড়ির সংখ্যা দিয়ে ভাগ করা। দামগুলো অনুমান (বাজার যাচাইয়ের আগে), আর সব সীমা `Plan.limits`-এ ডেটা হিসেবে থাকে, তাই কোড না বদলেই বদলানো যায়।

|  | Starter | Growth | Pro |
| --- | --- | --- | --- |
| মাসিক (বাংলাদেশ, অনুমান) | ৳১,৫০০ | ৳৩,৫০০ | ৳৭,৫০০ |
| বার্ষিক | ২ মাস ফ্রি | ২ মাস ফ্রি | ২ মাস ফ্রি |
| গাড়ি | ১০ | ৪০ | সীমাহীন |
| লোকেশন | ১ | ৩ | সীমাহীন |
| স্টাফ | ৩ | ১০ | সীমাহীন |
| অনলাইন পেমেন্ট | ✓ | ✓ | ✓ |
| মাসে SMS (অতিরিক্ত প্রিপেইড) | ২০০ | ১,০০০ | ৩,০০০ |
| কাস্টম ডোমেইন | — | ১টি | ৩টি |
| "Powered by Renten" সরানো | — | ✓ | ✓ |
| চালক ম্যানেজমেন্ট, কুপন | — | ✓ | ✓ |
| কাস্টম রোল, অডিট লগ, একাধিক হোম লেআউট | — | — | ✓ |
| API ও ওয়েবহুক, নিজস্ব SMS sender ID | — | — | ✓ |
| সাপোর্ট | ইমেইল | ইমেইল + WhatsApp | অগ্রাধিকার, অনবোর্ডিং সহায়তা |

**সীমা প্রয়োগ:** `Entitlements.require("vehicles")` service স্তরে চেক করে ও আপগ্রেড লিংকসহ ব্যাখ্যা দেয়। ডাউনগ্রেডে সীমার বেশি গাড়ি মুছে যায় না, শুধু নতুন যোগ আটকায় ও অতিরিক্ত গাড়ি পাবলিক সাইটে লুকায়। বুকিংয়ের উপর কমিশন নেওয়া হয় না; টেন্যান্টের আয় পুরোটাই তাদের, যা বিক্রির সময় শক্ত যুক্তি।

## Roadmap ও migration

চারটি ধাপ; প্রতিটি ধাপ শেষ হয় একটি পরিমাপযোগ্য গেট পার হলে। সময়কাল একজন ফুল-টাইম ডেভেলপার ধরে অনুমান।

> [embedded content: Roadmap · ৪ ধাপ, ৩ গেট (স্কেল অনুযায়ী নয়) — see the source doc]

ধাপ ১ ইচ্ছা করে single-tenant: আগে একটি আসল কোম্পানিতে বুকিং ইঞ্জিন প্রমাণ করা, তবে কোড শুরু থেকেই `django-tenants`-এর কাঠামোয় (SHARED/TENANT apps আলাদা), তাই ধাপ ২-এ কোনো রিরাইট লাগবে না।

### বর্তমান repo থেকে নতুন কাঠামোতে

`rahidulislam/car_rental` (Django 2020) আর নতুন UI কিট থেকে কী কোথায় যাবে:

| পুরনো | নতুন | কী করতে হবে |
| --- | --- | --- |
| `car.Car`, `car.Category` | `fleet.VehicleCategory` + `fleet.Vehicle` | মডেল ভাগ; `price_per_day` → `RatePlan` |
| `booking.BookingCar` | `bookings.Booking` | নতুন করে লেখা; `ordered`/`delivered` → `status`; তারিখ+সময় → `tstzrange` |
| `booking.QuickBookingCar` | বাদ | সার্চ ফর্ম এখন query string, মডেল নয় |
| `booking.ExtraBenifit` | `pricing.Extra` | বানান ঠিক; `unit` যোগ |
| `home.Banner`, `Feature`, `FeatureItem` | `cms.HomePage` StreamField ব্লক | ডেটা migration দরকার নেই (নমুনা কনটেন্ট) |
| `home.SocialMedia`, `OfficeTimeLocation` | `cms.SiteSettings`, `fleet.Location` | — |
| `accounts` (custom User) | `accounts.User` (ফোন-ভিত্তিক) | নতুন project-এ শুরু থেকেই custom User |
| `renten.zip` UI কিট | `templates/`, `static/`, `shared/i18n` | `demo_data.py` সরিয়ে service ডাকা |

পুরনো কোড ছোট (\~১২০ লাইন view) ও প্রোডাকশন ডেটা নেই, তাই নতুন repo। পুরনো repo archive করে দিন, আর ফাঁস হওয়া `SECRET_KEY` কোথাও ব্যবহার হলে বদলান।

## Architecture review ও extensibility

প্রথম খসড়ার রিভিউতে একটি বাগ ও ছয়টি ফাঁক পাওয়া গেছে; সবগুলো এখন সংশ্লিষ্ট সেকশনে সমাধান সহ আছে। নিচের নিয়মগুলো মানলে নতুন ফিচার আগের ডিজাইন না ভেঙে যোগ করা যায়।

### Review-এর ফলাফল

| সমস্যা | ঝুঁকি | সমাধান | কোথায় |
| --- | --- | --- | --- |
| Hold লুপে savepoint ছিল না | দ্বিতীয় গাড়িতে `InternalError` | প্রতি চেষ্টায় নিজস্ব `atomic()` | Code architecture |
| VAT ও ইনভয়েস নেই | পরে Charge/Payment মডেল ভাঙতে হত | TaxRate, Invoice, ফাঁকহীন নম্বর | Payments |
| ইভেন্টে ভার্সন নেই | টেন্যান্টের ইন্টিগ্রেশন ভাঙবে | versioned contract + schema test | Code architecture |
| Wagtail Site সিঙ্ক নেই | কাস্টম ডোমেইনে ভুল URL/404 | default Site + hostname সিঙ্ক | কাস্টম ডোমেইন |
| বুকিং পরিবর্তন অস্পষ্ট | snapshot ওভাররাইট, হিসাব হারাবে | `BookingAmendment` | Booking engine |
| সব schema ঘোরা periodic job | টেন্যান্ট বাড়লে ধীর | `ScheduledJob` (public) | Infrastructure |
| পদ্ধতিগত ঘাটতি | সিদ্ধান্তের কারণ ও গ্রহণযোগ্যতা অস্পষ্ট | ADR log, context map, acceptance criteria, test strategy | এই সেকশন |

### Extensibility-র নিয়ম (প্রতিটি PR-এ মানতে হবে)

1. **Additive first:** নতুন ফিচার = নতুন ক্লাস, ফিল্ড, ইভেন্ট বা ফ্ল্যাগ; পুরনো পাবলিক ইন্টারফেস বদলানো নিষেধ।
2. **Migration expand → contract:** কলাম মোছা/নাম বদল অন্তত দুই রিলিজে।
3. **Contract test সবুজ:** API OpenAPI diff, ইভেন্ট JSON Schema, gateway contract suite।
4. **মডিউল সীমা:** import-linter ভাঙলে PR ব্লক।
5. **নতুন ফিচার ফ্ল্যাগের পেছনে:** প্রথমে পাইলট টেন্যান্টে, তারপর প্ল্যান অনুযায়ী।
6. **গুরুত্বপূর্ণ সিদ্ধান্ত = নতুন ADR:** আগের ADR মোছা হয় না, `Superseded by ADR-0xx` লেখা হয়।

### Context map

> [embedded content: Context map · ১১টি bounded context, platform ও shared kernel — see the source doc]

নির্ভরতা একমুখী: upstream context কখনো downstream-কে ডাকে না, বরং ইভেন্ট প্রকাশ করে। তাই নতুন downstream (যেমন loyalty পয়েন্ট, accounting export) যোগ করতে bookings-এর কোড ছুঁতে হয় না, শুধু নতুন ইভেন্ট গ্রাহক লাগে।

### ADR log

প্রতিটি ADR `docs/adr/NNN-title.md` ফাইলে (Context · Decision · Consequences · Status)।

| ADR | সিদ্ধান্ত | মূল কারণ | কখন পুনর্বিবেচনা |
| --- | --- | --- | --- |
| 001 | Schema-per-tenant (`django-tenants`) | Wagtail আলাদাকরণ, ডেটা ফাঁসের ঝুঁকি কম | ১,০০০+ টেন্যান্ট বা migration > ১০ মিনিট |
| 002 | Modular monolith, মাইক্রোসার্ভিস নয় | ছোট টিম, এক ডিপ্লয়, transaction সহজ | একটি context-এর লোড বা টিম আলাদা হলে সেটা আলাদা সার্ভিস |
| 003 | Server-rendered (Tailwind + htmx), SPA নয় | কম JS, দ্রুত SEO, এক ভাষায় টিম | অফলাইন-ভারী স্টাফ অ্যাপ লাগলে (Flutter) |
| 004 | কাস্টমারের টাকা সরাসরি টেন্যান্টের মার্চেন্ট অ্যাকাউন্টে | aggregator লাইসেন্স এড়ানো | মার্কেটপ্লেস মডেলে গেলে |
| 005 | ডাবল বুকিং আটকায় PostgreSQL exclusion constraint | রেস-মুক্ত, অ্যাপ বাগেও নিরাপদ | — (মৌলিক) |
| 006 | Transactional outbox + versioned ইভেন্ট | নির্ভরযোগ্য নোটিফিকেশন ও ওয়েবহুক | ইভেন্ট ভলিউম বাড়লে broker (Redis Streams/NATS) |
| 007 | টাকা = integer পয়সা, সময় = tz-aware half-open range | রাউন্ডিং ও ওভারল্যাপ বাগ এড়ানো | — |
| 008 | Immutable ইনভয়েস, সংশোধন = ক্রেডিট নোট | আইনি ও অডিট প্রয়োজন | — |
| 009 | Time-based কাজ `ScheduledJob` (public) দিয়ে | টেন্যান্ট সংখ্যার সাথে খরচ বাড়ে না | — |
| 010 | সাবডোমেইন সবসময় থাকে, কাস্টম ডোমেইন ঐচ্ছিক primary | ডাউনগ্রেড/DNS ভুলে সাইট বন্ধ হয় না | — |

### Acceptance criteria (P0, উদাহরণ)

| FR | Given / When / Then |
| --- | --- |
| FR-02 | একটি ক্যাটাগরির দুটি গাড়ির একটি ওই সময়ে বুকড / কাস্টমার খোঁজে / ক্যাটাগরি "১টি খালি" দেখায়, p95 < ৩০০ ms |
| FR-05 | শেষ খালি গাড়িতে ২টি hold একই মুহূর্তে / দুটোই পাঠানো হয় / ঠিক একটি HELD, অন্যটি `NoVehicleAvailable` |
| FR-05 | hold-এর ১৫ মিনিট পার / পেমেন্ট আসেনি / ১ মিনিটের মধ্যে EXPIRED, গাড়ি খালি |
| FR-05 | একই webhook দুবার আসে / দুটোই প্রসেস / একটি Payment, একটি SMS |
| FR-08 | বাতিল নিয়ম ৪৮ ঘণ্টা/১০০% ও ২৪ ঘণ্টা/৫০% / ৩০ ঘণ্টা আগে বাতিল / ভাড়ার ৫০% + পুরো জামানত রিফান্ড |
| SR-01 | নতুন কোম্পানি / সাইন আপ শেষ / ৩০ সেকেন্ডে `<slug>.renten.app` চালু, বাংলা হোমপেজ সহ |
| SR-02 | Starter-এ ১০টি গাড়ি / ১১তম যোগ / সেভ আটকায়, আপগ্রেড লিংক দেখায় |
| NFR-04 | টেন্যান্ট A-র স্টাফ লগইন / B-এর বুকিং ID দিয়ে URL/API কল / 404, অডিট লগে এন্ট্রি |

বাকি FR-গুলোর criteria প্রতিটি টিকিটে একই ফরম্যাটে; criteria ছাড়া টিকিট sprint-এ ঢোকে না।

### Test strategy

| স্তর | কী যাচাই করে | টুল | কখন |
| --- | --- | --- | --- |
| Unit | domain নিয়ম: দাম, বাতিল, state transition, ট্যাক্স | pytest, hypothesis (property-based দাম) | প্রতি PR |
| Integration | repository, exclusion constraint, কনকারেন্ট hold | pytest + আসল PostgreSQL (testcontainers) | প্রতি PR |
| Isolation | ক্রস-টেন্যান্ট ডেটা পাওয়া যায় না (সব URL ও API স্বয়ংক্রিয়ভাবে) | দুই টেন্যান্ট fixture | প্রতি PR |
| Contract | gateway adapter, OpenAPI diff, ইভেন্ট schema | sandbox gateway, schemathesis | প্রতি PR + nightly sandbox |
| E2E | খোঁজা → বুক → পে → কনফার্ম, en/bn, মোবাইল ভিউপোর্ট | Playwright | main-এ merge |
| Load | NFR-01: ২০০ টেন্যান্ট, খোঁজা ও hold-এ স্পাইক | k6 / Locust | প্রতি রিলিজের আগে |
| Architecture fitness | মডিউল সীমা, কোনো view-এ ORM নেই | import-linter, কাস্টম ruff rule | প্রতি PR |

## Risks ও open questions

| ঝুঁকি | প্রভাব | কমানোর উপায় |
| --- | --- | --- |
| ছোট rent-a-car কোম্পানি অনলাইন পেমেন্ট মার্চেন্ট অ্যাকাউন্ট খুলতে পারে না | অনলাইন বুকিং কম | কাউন্টার/ক্যাশ মোড প্রথম দিন থেকে; অনবোর্ডিংয়ে মার্চেন্ট আবেদনে সহায়তা |
| কোম্পানিগুলো এখনো Facebook/WhatsApp-এ বুকিং নেয় | সফটওয়্যারের মূল্য বোঝা কঠিন | ফোন বুকিং সহজ করা (FR-06), WhatsApp শেয়ার লিংক, ক্যালেন্ডারই প্রধান বিক্রয় যুক্তি |
| ক্রস-টেন্যান্ট ডেটা ফাঁস | ব্যবসা শেষ | schema-per-tenant, CI আইসোলেশন টেস্ট, বাইরের pentest |
| পেমেন্ট webhook হারানো | টাকা কাটা গেছে কিন্তু বুকিং নেই | রিকনসিলিয়েশন জব, অটো রিফান্ড নিয়ম, অ্যালার্ট |
| Migration সময় টেন্যান্টের সাথে বাড়ে | ডিপ্লয় ধীর | সমান্তরাল executor, expand/contract, ADR-001-এর পুনর্বিবেচনার সীমা |
| একজন ডেভেলপারের উপর নির্ভরতা | সাপোর্ট ও গতি | বোরিং স্ট্যাক, ম্যানেজড সার্ভিস, runbook, টেস্ট কভারেজ |

### Open questions

- [ ] বাংলাদেশের ব্যক্তিগত ডেটা সুরক্ষা আইন কি এনআইডি/লাইসেন্সের ছবি দেশের ভেতরে রাখা বাধ্যতামূলক করে? (আইনজীবীর মতামত নিন)
- [ ] কোন SMS গেটওয়ে প্রথমে, আর বাংলা SMS-এর প্রতি সেগমেন্ট খরচ কত?
- [ ] প্ল্যাটফর্ম বিলিংয়ের জন্য আপনার (Rauhnova) নিজস্ব মার্চেন্ট অ্যাকাউন্ট ও ট্রেড লাইসেন্স তৈরি?
- [ ] প্রোডাক্টের চূড়ান্ত নাম ও ডোমেইন (এখানে "Renten" / `renten.app` ধরে নেওয়া)।
- [ ] পাইলটের জন্য ঢাকার কোন ২–৩টি কোম্পানি?
- [ ] Pro প্ল্যানে হোয়াইট-লেবেল অ্যাপ কি আলাদা দামে বিক্রি হবে?
