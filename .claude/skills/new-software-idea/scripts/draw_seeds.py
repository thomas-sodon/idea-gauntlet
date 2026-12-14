#!/usr/bin/env python3
"""Draw random territories (domain x job x shift) to explore for a new software idea.

Language models asked for an idea drift toward the same handful of domains.
Drawing territories with real randomness pushes exploration into unusual
combinations of domain, job, and shift, which is where unbuilt software is most
likely to be found.

A territory is a place to look for a problem people already pay to solve, so
by default it is a domain, a job (something people there need done), and a kind
of recent change. Domains favor buyers who can pay by card on their own and can
be reached without a sales process. What the product turns out to be (a tool, a
service the software runs, data it holds) comes after the problem, not before.

Two opt-in copy rules add a fourth axis. Under data is the product (--copy-rule
data), every idea sells data: collected, built, transformed, and kept current by
open-source software, and offered for purchase through it. A fork takes the
code, and with a bigger marketing budget it takes the code's audience too; it
doesn't take the data. So each territory then carries a kind of data that a
product could be the first to hold, and each job is something people need data
for. Under copies help (--copy-rule help) the data also has to be something
every copy feeds. Under private source (--copy-rule private) the code stays
closed and territories are drawn as under the default: a domain, a job, and a
shift, with no data axis.

Every domain is tagged by rough US market size, in two tiers. By default
(--scale xl), only domains with roughly 60,000 or more businesses, or 1,000,000
or more people, are drawn; --scale large lowers that to roughly 20,000
businesses or 200,000 people, and --scale any draws from every domain. An idea names a specific moment, and that moment usually
reaches only 10-35% of its domain, so the domain has to be big enough that the
slice still holds the buyers a self-serve product needs: about 7,000-17,000 at
$20-50 a month and a 3% paying share to reach $10k a month (twice that leaves
room for a red team to cut the count), and several times that at consumer prices. In the ledger's first 286 ideas, every
vetted idea with fewer than about 6,000 buyers died on revenue, and every idea
that passed kept at least about 20,000 buyers after narrowing. Size is also the
density that data pooled from users needs to fill in each metro. The tags are rough
judgments, not counts; the quick screen and vetting still need a linked count
of each idea's own buyers.

Usage:
    python3 draw_seeds.py                                # 5 territories, from domains with a very large market
    python3 draw_seeds.py --scale large                  # domains with a large market or bigger
    python3 draw_seeds.py --scale any                    # every domain, the long tail included
    python3 draw_seeds.py --n 6 --pool developer
    python3 draw_seeds.py --domain "dental labs"         # fixed domain; the job and shift vary
    python3 draw_seeds.py --copy-rule data               # under data is the product: each territory also carries a kind of data
    python3 draw_seeds.py --avoid-file ideas/LEDGER.md   # skip domains explored before
    python3 draw_seeds.py --avoid-file ideas/LEDGER.md --revisit-tag "data product;"   # but look again where only runs under the data rule looked
    python3 draw_seeds.py --avoid-file ideas/LEDGER.md --revisit-before 2026-11-25   # or where only runs before a day looked
    python3 draw_seeds.py --exclude "florists" --exclude "dental labs"   # redraw, skipping these
    python3 draw_seeds.py --seed 42 --json
"""

import argparse
import datetime
import json
import functools
import random
import re
import sys
from pathlib import Path

POOLS = {
    "business": [
        # trades and field services
        "HVAC contractors", "electrical contractors", "plumbers", "roofing contractors",
        "elevator inspectors", "fire sprinkler inspectors", "pest control operators",
        "pool service technicians", "arborists", "locksmiths", "chimney sweeps",
        "septic system services", "solar installers", "well drillers", "sign shops",
        "glass and glazing contractors", "welding shops", "machine shops",
        "garage door installers", "appliance repair technicians", "commercial cleaning companies",
        "window cleaners", "fence installers", "insulation contractors", "flooring installers",
        "piano technicians",
        # agriculture and food production
        "dairy farms", "small wineries", "craft breweries", "commercial beekeepers",
        "aquaculture farms", "greenhouse growers", "cattle ranchers", "mushroom farms",
        "food trucks", "commercial bakeries", "small meat processors",
        "farmers' market vendors", "maple syrup producers", "cideries", "hop growers",
        "CSA farms", "orchards", "flower farms", "hydroponic growers", "coffee roasters",
        "craft distilleries", "cheesemakers", "commercial fishing boat operators", "oyster farms",
        "Christmas tree farms", "shared commercial kitchens",
        # health and care outside hospitals
        "dental labs", "independent pharmacies", "veterinary clinics", "medical billing companies",
        "physical therapy clinics", "audiologists", "independent optometrists", "midwives",
        "speech-language pathologists", "occupational therapists", "mobile phlebotomists",
        "sleep clinics", "orthotics and prosthetics clinics", "compounding pharmacies",
        "doulas", "massage therapists", "medical couriers", "mobile veterinarians",
        "equine veterinarians",
        # professional services
        "court reporters", "freelance translators", "medical interpreters", "land surveyors",
        "patent attorneys", "immigration lawyers",
        "small accounting firms", "payroll bureaus", "independent insurance adjusters",
        "forensic accountants", "small architecture firms", "structural engineers",
        "grant writers", "executive recruiters", "bookkeepers", "notaries", "process servers",
        "private investigators", "real estate appraisers", "public adjusters",
        "family law mediators", "expert witnesses", "trust and estate attorneys",
        "freelance technical writers", "energy auditors", "fractional CFOs",
        "translation agencies",
        # logistics and transport
        "freight brokers", "small trucking fleets", "moving companies", "courier services",
        "customs brokers", "cold-chain distributors", "small warehouse operators",
        "towing companies", "marinas", "fixed-base operators at small airports",
        "aircraft maintenance shops", "charter boat operators", "auto salvage yards",
        "independent auto repair shops", "tire shops", "boat repair yards",
        "last-mile delivery contractors",
        # retail, hospitality and leisure
        "independent bookstores", "florists", "bike shops", "musical instrument repair shops",
        "thrift stores", "consignment shops", "pawn shops", "antique dealers",
        "rare book dealers", "independent wine shops", "bed and breakfasts",
        "campgrounds and RV parks", "escape rooms", "bowling alleys", "climbing gyms",
        "golf courses", "ski rental shops", "laundromats", "dry cleaners", "car washes",
        "tattoo studios", "barbershops", "nail salons", "pet groomers", "dog daycares",
        "boarding kennels", "horse boarding stables", "yoga studios", "trampoline parks",
        "vintage clothing resellers", "comic book shops", "board game cafes", "hostels",
        "vacation rental cleaners", "tour guides", "fishing guides", "hunting outfitters",
        "dive shops", "surf schools",
        # creative and media
        "wedding photographers", "videographers", "podcast producers", "voice actors",
        "session musicians", "independent music teachers", "dance studios",
        "community theaters", "film location scouts", "costume shops",
        "stage lighting rental companies", "independent record labels", "literary agents",
        "small presses", "freelance illustrators", "professional game masters",
        "subtitle translators", "museum exhibit designers", "audiobook narrators",
        "muralists", "event DJs", "wedding planners", "independent concert promoters",
        "art galleries", "framing shops", "jewelry makers", "luthiers",
        # construction and property
        "general contractors", "small landlords", "HOA boards", "home inspectors",
        "fire and water restoration contractors", "demolition contractors",
        "scaffolding rental companies", "cabinet makers", "modular home builders",
        "self-storage operators", "coworking spaces", "concrete contractors",
        "equipment rental yards", "building commissioning agents",
        "historic preservation contractors", "interior designers", "kitchen remodelers",
        "real estate photographers", "short-term rental managers",
        "mobile home park operators", "student housing managers",
        # manufacturing and industrial
        "injection molding shops", "metal fabricators",
        "commercial print shops", "packaging suppliers", "small textile mills",
        "garment workshops", "3D printing service bureaus", "PCB assembly shops",
        "indie cosmetics formulators", "candle and soap makers",
        "recycling centers", "scrap metal yards", "e-waste recyclers", "sawmills",
        "powder coating shops", "pallet manufacturers", "boat builders",
        "calibration labs", "testing laboratories",
        # ceremonies and events
        "funeral homes", "cemeteries", "crematories", "monument makers", "wedding venues",
        "event rental companies", "caterers", "wedding officiants", "photo booth operators",
        "conference AV companies", "festival organizers", "trade show organizers",
        "running race directors",
        # finance and niche commerce
        "tax preparers", "crop insurance agents", "auctioneers", "estate sale companies",
        "coin dealers", "sports card shops",
        "independent insurance agencies", "mortgage brokers", "bail bond agents",
        "watch repair shops", "independent jewelers",
        # education businesses
        "driving schools", "tutoring centers", "test prep companies", "language schools",
        "swim schools", "martial arts schools", "music schools", "flight schools",
        "cooking schools", "daycare centers", "after-school programs", "summer camps",
        "small private schools", "dog trainers", "horse riding schools",
        "CPR and first aid trainers", "continuing-education providers for licensed professionals",
        # solo service providers and online sellers
        "mobile car detailers", "lash and brow artists", "booth-renting hair stylists",
        "makeup artists", "personal trainers", "house cleaners", "handymen",
        "junk removal companies", "mobile mechanics", "pressure washing businesses",
        "lawn care operators", "cottage food bakers", "custom cake decorators",
        "real estate agents", "dog walkers and pet sitters", "personal chefs", "private tutors",
        "mobile bartenders", "Etsy sellers", "eBay and Poshmark resellers", "Amazon FBA sellers",
        "Shopify store owners", "print-on-demand sellers", "UGC creators",
        "freelance video editors",
        # large owner-operated markets
        "independent restaurants", "independent coffee shops", "dental practices",
        "chiropractors", "hair salons", "home daycare providers",
        "therapists in private practice", "freelance graphic designers",
        "solo and small law firms", "property managers", "independent gyms", "auto body shops",
        # environment and land
        "asbestos abatement contractors", "stormwater compliance consultants",
        "wildlife removal services", "tree nurseries", "landscapers", "irrigation contractors",
        "snow removal contractors", "golf course superintendents", "wetland consultants",
        "drone survey operators", "forestry contractors", "soil testing labs",
        "composting facilities",
    ],
    "consumer": [
        # hobbies
        "amateur astronomers", "birders", "ham radio operators", "model railroaders", "quilters",
        "knitters", "hobby woodworkers", "home brewers", "sourdough bakers",
        "freshwater aquarium keepers", "reef tank keepers", "bonsai growers",
        "backyard beekeepers", "chess club players", "board game groups",
        "tabletop RPG groups", "LARPers", "cosplayers", "miniature painters", "coin collectors",
        "stamp collectors", "vinyl record collectors", "mechanical keyboard enthusiasts",
        "hobby drone pilots", "RC car racers", "amateur rocketry clubs", "metal detectorists",
        "fossil hunters", "genealogy researchers", "urban sketchers", "calligraphers",
        "hobby ceramicists", "hobby blacksmiths", "ultramarathon runners",
        "open-water swimmers", "rock climbers", "cavers", "backcountry skiers",
        "recreational sailors", "sea kayakers", "fly fishers", "hunters", "mushroom foragers",
        "allotment gardeners", "seed savers", "homesteaders", "off-grid cabin owners",
        "van-lifers", "full-time RVers", "classic car restorers", "motorcycle tourers",
        "storm spotters", "puzzle hunters", "speedrunners", "retro game collectors",
        "pinball enthusiasts", "home espresso enthusiasts", "fermentation hobbyists",
        "perfume hobbyists", "houseplant collectors", "orchid growers", "koi pond keepers",
        "backyard chicken keepers", "pigeon racers", "dog agility competitors", "equestrians",
        "amateur actors", "community choir singers", "barbershop quartets",
        "amateur orchestra musicians", "church bell ringers", "folk dancers",
        "local history societies", "geocachers", "trail runners", "disc golfers",
        "pickleball players", "rec league soccer teams", "masters swimmers",
        # life situations
        "new parents of twins", "parents of kids with food allergies",
        "caregivers of parents with dementia", "people with type 1 diabetes",
        "people with celiac disease", "people in addiction recovery", "co-parents after divorce",
        "foster parents", "adoptive parents", "military families relocating", "expats",
        "international students", "immigrants navigating visa paperwork", "retirees downsizing",
        "executors of an estate", "families arranging a funeral", "couples planning a wedding",
        "first-time home buyers", "renters sharing a house", "adults with ADHD",
        "blind and low-vision people", "Deaf and hard-of-hearing people", "wheelchair users",
        "adults learning to drive", "career changers", "recently laid-off workers",
        "gig workers on multiple apps", "accidental landlords", "exotic pet owners",
        "owners of senior dogs", "horse owners", "multi-generational households",
        "people with long COVID", "parents of competitive youth athletes",
        "homeschooling families", "people moving abroad with pets",
        "people with chronic migraines", "organ transplant recipients", "new widows and widowers",
        "people with hearing aids", "night-shift workers", "seasonal workers",
        "people applying for disability benefits", "parents of kids with IEPs",
        "older adults living alone", "people recovering from surgery at home",
        # communities
        "church volunteer coordinators", "mosque and temple committees", "community gardens",
        "mutual aid groups", "neighborhood associations", "amateur sports leagues",
        "youth sports referees", "marching band boosters", "scout troops", "PTA boards",
        "alumni associations", "fan fiction writers", "Wikipedia editors", "citizen scientists",
        "volunteer search and rescue teams", "food pantries", "animal rescue foster networks",
        "tool libraries", "repair cafes", "makerspaces", "co-housing communities",
        "housing co-ops", "esports clubs", "Discord community moderators", "book clubs",
        "running clubs", "cycling clubs", "veterans' groups", "service clubs (Rotary, Lions)",
        "community radio stations", "historical reenactors",
    ],
    "developer": [
        "database schema migrations", "flaky test suites", "monorepo builds", "CI pipeline costs",
        "cloud cost allocation", "on-call handoffs", "incident postmortems",
        "API deprecation and versioning", "SDK generation", "i18n and localization workflows",
        "accessibility testing", "mobile app release management", "app store review compliance",
        "feature flag cleanup", "dead code removal", "dependency upgrades",
        "open-source license compliance", "SBOMs and supply-chain security", "secrets rotation",
        "infrastructure drift", "Terraform state management", "Kubernetes rightsizing",
        "data pipeline quality", "dbt projects", "ML model monitoring",
        "LLM prompt regression testing", "LLM API cost tracking", "GPU scheduling for small teams",
        "embedded firmware OTA updates", "FPGA development", "robotics software (ROS)",
        "game asset pipelines", "game localization", "shader debugging",
        "reproducible scientific computing", "Jupyter notebook hygiene", "bioinformatics pipelines",
        "HPC job scheduling", "spreadsheet-to-app migrations", "browser extension development",
        "WebAssembly tooling",
        "edge functions", "webhook reliability", "OAuth integration testing",
        "payment integration testing", "test data management", "PII leaking into logs",
        "GDPR data subject requests", "audit logging", "code review load", "developer onboarding",
        "internal documentation freshness", "architecture decision records", "tech debt tracking",
        "open-source issue triage", "semantic versioning enforcement",
        "performance regression detection", "frontend bundle size", "visual regression testing",
        "design tokens between design and code", "API documentation drift",
        "GraphQL schema governance", "protobuf and gRPC schema management",
        "mobile crash symbolication", "device lab testing", "IoT fleet provisioning",
        "PLC programming for industrial automation", "AI coding agent oversight",
        "MCP server development",
        "debugging agent tool calls", "framework-to-framework codebase migrations",
        "SQL query performance", "data warehouse costs", "spreadsheet formula auditing",
        "home lab self-hosting", "dev environment setup", "git history archaeology",
        "code ownership mapping", "cross-repo refactoring", "third-party API rate limits",
        "HTML email development", "PDF generation", "time zone and date bugs",
        "printer and label integration", "hardware-in-the-loop testing",
        "DNS and TLS certificate management", "third-party SaaS dependency outages",
        "indie game development", "Discord bot development", "Home Assistant automations",
        "Shopify app and theme development", "WordPress plugin maintenance", "local LLM setups",
        "Raspberry Pi and Arduino projects",
    ],
    "public": [
        # public-sector and nonprofit workers who buy their own tools (agencies buy
        # through procurement, so they're left out)
        "public school teachers", "substitute teachers", "teaching assistants", "school nurses",
        "school counselors", "special education teachers", "school librarians",
        "public librarians", "adjunct professors", "graduate students", "postdocs",
        "academic researchers", "academic journal reviewers", "academic conference organizers",
        "field ecologists", "archaeologists", "marine biologists", "wildlife biologists",
        "park rangers", "agricultural extension agents", "citizen weather observers",
        "poll workers", "volunteer firefighters", "EMTs and paramedics", "911 dispatchers",
        "probation officers", "public defenders", "legal aid attorneys", "court interpreters",
        "child welfare caseworkers", "social workers", "community health workers",
        "home visiting nurses", "Medicaid enrollment navigators", "veterans service officers",
        "homeless outreach workers", "refugee resettlement caseworkers",
        "food pantry coordinators", "small nonprofit directors", "code enforcement officers",
        "building inspectors", "environmental health inspectors", "animal control officers",
        "city arborists", "municipal pool lifeguards", "snowplow drivers", "corrections officers",
        "small museum curators", "archivists", "museum docents", "student newspaper editors",
        "public radio producers", "school board members", "fish hatchery technicians",
        "mosquito control technicians", "school bus drivers",
    ],
}

# Domains with a large market: roughly 20,000+ US businesses (business pool) or
# 200,000+ people (the other pools). These are rough judgments, used by --scale large.
LARGE = {
    # business
    "HVAC contractors", "electrical contractors", "plumbers", "roofing contractors",
    "pest control operators", "commercial cleaning companies", "food trucks",
    "veterinary clinics", "physical therapy clinics", "massage therapists",
    "small accounting firms", "bookkeepers", "notaries", "real estate appraisers",
    "freelance translators", "small trucking fleets", "independent auto repair shops",
    "laundromats", "car washes", "barbershops", "nail salons", "pet groomers", "yoga studios",
    "wedding photographers", "videographers", "independent music teachers", "dance studios",
    "freelance illustrators", "general contractors", "small landlords", "HOA boards",
    "home inspectors", "interior designers", "short-term rental managers", "caterers",
    "tax preparers", "independent insurance agencies", "daycare centers", "cattle ranchers",
    "mobile car detailers", "lash and brow artists", "booth-renting hair stylists",
    "makeup artists", "personal trainers", "house cleaners", "handymen",
    "pressure washing businesses", "lawn care operators", "cottage food bakers",
    "real estate agents", "dog walkers and pet sitters", "private tutors", "Etsy sellers",
    "eBay and Poshmark resellers", "Amazon FBA sellers", "Shopify store owners",
    "print-on-demand sellers", "UGC creators", "freelance video editors", "landscapers",
    "independent restaurants", "independent coffee shops", "dental practices",
    "chiropractors", "hair salons", "home daycare providers",
    "therapists in private practice", "freelance graphic designers",
    "solo and small law firms", "property managers", "independent gyms", "auto body shops",
    # consumer
    "birders", "hobby woodworkers", "home brewers", "knitters", "quilters",
    "freshwater aquarium keepers", "board game groups", "tabletop RPG groups", "cosplayers",
    "coin collectors", "vinyl record collectors", "mechanical keyboard enthusiasts",
    "hobby drone pilots", "genealogy researchers", "rock climbers", "recreational sailors",
    "fly fishers", "hunters", "mushroom foragers", "homesteaders", "van-lifers",
    "full-time RVers", "classic car restorers", "motorcycle tourers", "retro game collectors",
    "home espresso enthusiasts", "houseplant collectors", "backyard chicken keepers",
    "equestrians", "geocachers", "trail runners", "disc golfers", "pickleball players",
    "parents of kids with food allergies", "caregivers of parents with dementia",
    "people with type 1 diabetes", "people with celiac disease", "people in addiction recovery",
    "co-parents after divorce", "foster parents", "military families relocating", "expats",
    "international students", "immigrants navigating visa paperwork", "retirees downsizing",
    "executors of an estate", "families arranging a funeral", "couples planning a wedding",
    "first-time home buyers", "renters sharing a house", "adults with ADHD",
    "blind and low-vision people", "Deaf and hard-of-hearing people", "wheelchair users",
    "career changers", "recently laid-off workers", "gig workers on multiple apps",
    "accidental landlords", "owners of senior dogs", "horse owners",
    "multi-generational households", "people with long COVID",
    "parents of competitive youth athletes", "homeschooling families",
    "people with chronic migraines", "new widows and widowers", "people with hearing aids",
    "night-shift workers", "seasonal workers", "people applying for disability benefits",
    "parents of kids with IEPs", "older adults living alone",
    "people recovering from surgery at home", "church volunteer coordinators",
    "neighborhood associations", "youth sports referees", "PTA boards", "scout troops",
    "book clubs", "Discord community moderators",
    # developer
    "flaky test suites", "CI pipeline costs", "cloud cost allocation", "dependency upgrades",
    "secrets rotation", "Terraform state management", "Kubernetes rightsizing",
    "LLM API cost tracking", "accessibility testing", "mobile app release management",
    "app store review compliance", "webhook reliability", "third-party API rate limits",
    "code review load", "performance regression detection", "frontend bundle size",
    "visual regression testing", "SQL query performance", "time zone and date bugs",
    "PDF generation", "HTML email development", "dev environment setup",
    "home lab self-hosting", "Home Assistant automations", "indie game development",
    "Discord bot development", "browser extension development", "AI coding agent oversight",
    "MCP server development", "Shopify app and theme development",
    "WordPress plugin maintenance", "local LLM setups", "Raspberry Pi and Arduino projects",
    # public
    "public school teachers", "substitute teachers", "teaching assistants", "school nurses",
    "school counselors", "special education teachers", "public librarians",
    "adjunct professors", "graduate students", "academic researchers",
    "academic journal reviewers", "poll workers", "volunteer firefighters",
    "EMTs and paramedics", "social workers", "community health workers",
    "corrections officers", "school bus drivers", "small nonprofit directors",
}
_unknown = LARGE - {d for domains in POOLS.values() for d in domains}
assert not _unknown, f"LARGE names domains missing from POOLS: {sorted(_unknown)}"

# Domains with a very large market: roughly 60,000+ US businesses (business pool)
# or 1,000,000+ people (the other pools), used by --scale xl. Each is also in
# LARGE. These are rough judgments, not counts.
XL = {
    # business
    "HVAC contractors", "electrical contractors", "plumbers", "roofing contractors",
    "commercial cleaning companies", "massage therapists", "small accounting firms",
    "bookkeepers", "notaries", "real estate appraisers", "small trucking fleets",
    "independent auto repair shops", "car washes", "barbershops", "nail salons",
    "pet groomers", "wedding photographers", "independent music teachers",
    "general contractors", "small landlords", "HOA boards", "interior designers",
    "short-term rental managers", "caterers", "tax preparers", "daycare centers", "cattle ranchers",
    "booth-renting hair stylists", "personal trainers", "house cleaners", "handymen",
    "lawn care operators", "real estate agents", "dog walkers and pet sitters",
    "private tutors", "Etsy sellers", "eBay and Poshmark resellers", "Amazon FBA sellers",
    "Shopify store owners", "print-on-demand sellers", "UGC creators",
    "freelance video editors", "landscapers", "independent restaurants", "dental practices",
    "hair salons", "home daycare providers", "therapists in private practice",
    "freelance graphic designers", "solo and small law firms", "property managers",
    # consumer
    "birders", "hobby woodworkers", "knitters", "quilters", "freshwater aquarium keepers",
    "board game groups", "tabletop RPG groups", "coin collectors", "vinyl record collectors",
    "genealogy researchers", "rock climbers", "recreational sailors", "fly fishers", "hunters",
    "houseplant collectors", "backyard chicken keepers", "equestrians", "trail runners",
    "disc golfers", "pickleball players", "parents of kids with food allergies",
    "caregivers of parents with dementia", "people with type 1 diabetes",
    "people with celiac disease", "people in addiction recovery", "co-parents after divorce",
    "expats", "international students", "immigrants navigating visa paperwork",
    "retirees downsizing", "executors of an estate", "families arranging a funeral",
    "couples planning a wedding", "first-time home buyers", "renters sharing a house",
    "adults with ADHD", "blind and low-vision people", "Deaf and hard-of-hearing people",
    "wheelchair users", "career changers", "recently laid-off workers",
    "gig workers on multiple apps", "owners of senior dogs", "horse owners",
    "multi-generational households", "people with long COVID",
    "parents of competitive youth athletes", "homeschooling families",
    "people with chronic migraines", "new widows and widowers", "people with hearing aids",
    "night-shift workers", "seasonal workers", "people applying for disability benefits",
    "parents of kids with IEPs", "older adults living alone",
    "people recovering from surgery at home", "book clubs",
    # developer
    "flaky test suites", "dependency upgrades", "code review load", "dev environment setup",
    "AI coding agent oversight", "Raspberry Pi and Arduino projects",
    # public
    "public school teachers", "teaching assistants", "graduate students", "small nonprofit directors",
}
assert XL <= LARGE, f"XL names domains missing from LARGE: {sorted(XL - LARGE)}"
TIERS = {"large": LARGE, "xl": XL}

# Slots per pool in each rotation of a mixed draw: of every 12 domains, about 6
# are businesses, 3 consumers, 2 public-sector, and 1 developer. Owner-operators
# buy self-serve, pay for tools by card, and produced 3 of the first 4 ideas that
# passed. Consumers pay less, and developer markets were the most crowded: over
# half of developer candidates already existed, and developers self-host.
POOL_WEIGHTS = {"business": 6, "consumer": 3, "developer": 1, "public": 2}

# What people in a domain need data for: each is a question that only a kept, current record can answer. A draw
# under data is the product or copies help takes its jobs from here, since there a candidate sells the data.
DATA_JOBS = [
    "look up what something should cost before agreeing to it",
    "quote, price, or estimate a job accurately",
    "negotiate with facts: what others paid, charged, or were offered",
    "audit a bill, statement, or payout against what it should have been",
    "compare offers, vendors, or options on facts instead of marketing",
    "check that a business, product, or credential is what it claims: licensed, insured, certified, in good standing",
    "vet a product, supplier, or venue on the official record before committing to it",
    "find out what a rule requires here and now, and what changed since last time",
    "check compliance with a rule while there is still time to fix it",
    "know the moment something changes: a price, a rule, a status, an opening",
    "watch a slow-moving risk and alert at the right moment",
    "track things that expire: certifications, permits, warranties, perishable stock",
    "see what is available now (stock, slots, capacity, openings) without calling around",
    "find which businesses or sites just became prospects, from a new permit, filing, or opening",
    "choose where to open, expand, bid, or apply",
    "pick the time: when it is cheapest, quietest, fastest, or most likely to succeed",
    "benchmark against peers on numbers nobody publishes",
    "measure something that is currently guessed",
    "forecast demand, workload, or supplies",
    "simulate 'what if' before committing money or effort",
    "decide whether to repair, replace, or walk away, from how similar cases turned out",
    "spot a problem early from data that is already being collected",
    "prove what was true on a past date: a price, a rule, a listing, a condition",
    "prove something happened: audit trail, evidence, chain of custody",
    "assemble scattered public data into something people can act on",
    "turn messy inputs (photos, PDFs, voice notes, emails) into structured records",
    "reconcile two sources of truth that drift apart",
    "translate between two vocabularies, code sets, or identifiers that don't line up",
    "find the right part, substitute, or compatible item",
    "find the right person, item, or document in a messy pile",
    "match supply and demand in a thin, local, or specialized market",
    "plan routes or sequences for people or vehicles",
    "keep the service history of physical things (equipment, instruments, vehicles, buildings)",
    "keep tax or legal records with minimal effort",
    "produce a document someone is required to deliver (compliance report, inspection record, filing)",
    "guide a newcomer through a confusing process with the facts for their own case",
    "turn rules of thumb into decisions backed by what actually happened",
    "reduce waste of materials, food, energy, or time",
    "detect fraud, spam, or fakes (including AI-generated ones)",
    "give AI agents and tools the current, structured facts they would otherwise guess",
]

# What people in a domain need done, whatever the product turns out to be: a tool, a service the software runs, data
# it holds, or a mix. The default draw takes its jobs from here, so a candidate starts from a problem people pay to
# solve and not from a dataset that could be built.
GENERAL_JOBS = [
    "replace a fragile spreadsheet or paper form that runs a recurring process",
    "produce a document someone is required to deliver (compliance report, inspection record, filing)",
    "prove something happened: audit trail, evidence, chain of custody",
    "coordinate a handoff between people, shifts, or organizations",
    "schedule or allocate a scarce resource (people, rooms, equipment, time slots)",
    "quote, price, or estimate a job accurately",
    "reconcile two sources of truth that drift apart",
    "spot a problem early from data that is already being collected",
    "capture an expert's know-how before it walks out the door",
    "turn messy inputs (photos, PDFs, voice notes, emails) into structured records",
    "find the right person, item, or document in a messy pile",
    "track things that expire: certifications, permits, warranties, perishable stock",
    "run a waitlist or queue fairly and transparently",
    "guide a newcomer through a confusing process step by step",
    "translate between two vocabularies or formats (expert and layperson, system A and system B)",
    "watch a slow-moving risk and alert at the right moment",
    "simulate 'what if' before committing money or effort",
    "check compliance with a rule while there is still time to fix it",
    "match supply and demand in a thin, local, or specialized market",
    "keep a group in sync without another meeting",
    "collect money for an awkward or irregular transaction (deposits, splits, installments)",
    "keep the service history of physical things (equipment, instruments, vehicles, buildings)",
    "run a checklist or inspection in the field, offline",
    "teach a skill through practice with feedback",
    "make something usable for people it currently excludes (vision, hearing, motor, language, literacy)",
    "reduce no-shows, cancellations, or last-minute gaps",
    "turn rules of thumb into automated decisions",
    "assemble scattered public data into something people can act on",
    "forecast demand, workload, or supplies",
    "plan routes or sequences for people or vehicles",
    "keep tax or legal records with minimal effort",
    "onboard and train seasonal, volunteer, or high-turnover staff",
    "compare offers or negotiate on someone's behalf",
    "move people off a tool or platform that is dying",
    "measure something that is currently guessed",
    "reduce waste of materials, food, energy, or time",
    "manage consent, permissions, or privacy obligations",
    "generate the boring-but-required communications (notices, reminders, disclosures)",
    "detect fraud, spam, or fakes (including AI-generated ones)",
    "share expensive equipment or space among many small users",
]

# Data jobs that say a general job over again in other words, left out of the default list so no job is drawn twice as often.
REWORDED = {
    "guide a newcomer through a confusing process with the facts for their own case",
    "translate between two vocabularies, code sets, or identifiers that don't line up",
    "turn rules of thumb into decisions backed by what actually happened",
    "compare offers, vendors, or options on facts instead of marketing",
}
JOBS = GENERAL_JOBS + [job for job in DATA_JOBS if job not in GENERAL_JOBS and job not in REWORDED]

SHIFTS = [
    "a new law, regulation, or compliance deadline (recent or coming soon)",
    "a platform or API that was shut down, deprecated, restricted, or repriced",
    "a capability that recently got cheap or runs locally (speech, vision, LLMs, on-device AI)",
    "a newly opened data source (open data, public API, mandated disclosure)",
    "a source that stopped publishing, moved behind a login, or started charging for what was free",
    "records moving online that used to be paper or PDF, or a portal that shows only today's state and keeps no history",
    "an incumbent tool that was acquired, sunset, or sharply repriced, leaving users stranded",
    "a workforce change: retirements, shortages, turnover, new licensing requirements",
    "a demographic or behavior shift (aging population, remote or solo work, new habits)",
    "hardware gaining adoption (smart glasses, wearables, phone LiDAR, satellite messaging, cheap sensors)",
    "a standard or protocol gaining adoption in the domain",
    "rising costs (insurance, energy, materials, labor) that make waste or risk newly expensive",
    "a recent high-profile failure, incident, or lawsuit that made a risk visible",
    "a new funding, grant, or subsidy program that brings new paperwork or reporting",
    "industry consolidation (roll-ups, private equity) squeezing independents",
    "climate and extreme weather changing how the work gets done",
    "AI-generated content, fraud, or spam creating a new problem in the domain",
    "AI agents starting to act on people's behalf, needing current facts, permissions, or checks they can't get from training data",
]

# Kinds of data a product could be the first to hold, keep current, and sell access to. Drawn only under data is the
# product (a fork takes the code, not this) and under copies help, where it also has to be something every copy feeds
# by default. The default draw has no data line: its territory is a domain, a job, and a shift.
DATA = [
    "a price record: what things actually cost, by place and date (quotes, fees, rates, invoices), kept as history",
    "a change log of rules: what each jurisdiction, agency, insurer, or platform requires, and when it changed",
    "an outcomes record: what happened after a decision (approvals and denials, wait times, pass rates, failures)",
    "public records that are scattered, unsearchable, or locked in PDFs, normalized into one queryable set (permits, filings, inspections, licenses, bids)",
    "a history of what sources show only as of today (availability, listings, schedules, terms, versions), captured before it is overwritten",
    "measurements the software takes itself on a schedule (uptime, speed, accuracy, wait, compatibility)",
    "a pooled record that each user's ordinary work adds to (prices paid, conditions found, sightings, outcomes)",
    "benchmarks that show each user how they compare with peers",
    "a crosswalk that links identifiers, names, or codes across systems that don't talk to each other",
    "a registry of what is current, from official sources: active licenses, valid certifications, live products, open facilities",
    "a calendar of deadlines, renewals, openings, and expirations pulled from many sources",
    "a warning feed: recalls, defects, rule changes, closures, or outages, matched to whom they affect",
    "a catalog of parts, products, or specifications with compatibility and substitutions",
    "a live map or feed assembled from many reports or sources",
]


# When a pool has no unexplored domain left at the requested scale, the draw widens to the next tier
# for that pool before it repeats a domain. It never widens from large to the long tail on its own.
WIDER = {"xl": ["xl", "large"], "large": ["large"], "any": ["any"]}


def normalize(domain):
    """A domain as it is compared: lower case, single spaces, no quotes, backticks, or punctuation around it."""
    return " ".join(str(domain).lower().split()).strip(" `'\"*_.,;:!?")


KNOWN = {normalize(d): d for names in POOLS.values() for d in names}
# Longest first, so "fossil hunters" is found before the "hunters" inside it. Compiled once: a ledger has hundreds of
# cells that are not pool domains (the person's own), and each is tried against every pattern.
PATTERNS = [(key, re.compile(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])")) for key in sorted(KNOWN, key=len, reverse=True)]


@functools.lru_cache(maxsize=None)
def pool_domains_in(text):
    """The pool domains a piece of text names: the text itself if it is one, else each one it holds as a whole phrase.

    A Domain cell written by hand may carry more than the name ("teaching assistants (user-directed)",
    "graduate students, small nonprofit directors"), and one --exclude may list several domains. A domain
    whose name sits inside a longer one that was found ("hunters" in "fossil hunters") is not counted too.
    """
    text = normalize(text)
    if text in KNOWN:
        return (text,)
    found = []
    for key, pattern in PATTERNS:
        if key in text and pattern.search(text):
            found.append(key)
            text = pattern.sub(" ", text)
    return tuple(found)


# What a ledger row's Status cell holds. The three scripts that read the ledger find the row's columns from it.
STATUS_CELL = re.compile(r"(?:selected|runner-up|scanned|killed: \S.*)$", re.I)


def ledger_cells(line):
    """One ledger row as (date, idea, status, domain, note, fault), or None for any other line.

    The table has five cells, split here on the pipes the row doesn't escape ("\\|" stays in its cell).
    A pipe typed inside the Idea adds a cell and shifts every column after it, and a cell left out
    shifts them the other way, so the columns aren't counted off. In a row with n cells too many,
    the Status has moved at most n cells to the right: it is the third cell if that reads as a
    status (the pipes are in the Note), else the cell n to the right of it (they are in the Idea),
    else the first cell between the two that does. In a row with cells missing it is the third cell
    or the one after it, else the second (the Date or the Idea was left out). The Idea is what lies
    between the Date and the Status, the Domain is the cell after the Status, and the Note is the
    rest. A row with no such cell is read by position, and a cell the row lacks comes back empty.

    fault is empty for a row with five cells and its Status in the third; otherwise it says what is
    off, for the caller to pass on, since such a row may still have been misread (five cells with
    the Status fourth is a pipe in the Idea and no Note, or the Status and the Domain swapped). The
    header, the separator, and a line of fewer than four cells with neither a date in front nor a
    status after its first cell (another table's row) are not rows. draw_seeds.py,
    ledger_index.py, and check_brief.py each carry this function, word for word, so that each
    still runs on its own.
    """
    line = line.strip()
    if not line.startswith("|"):
        return None
    cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", re.sub(r"(?<!\\)\|$", "", line[1:]))]
    found = len(cells)
    dated = bool(re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", cells[0]))
    if found < 2 or not any(cells) or cells[0].lower() == "date" or all(re.fullmatch(r":?-+:?", c) for c in cells):
        return None  # not a row, or the header or the separator row
    if found < 4 and not dated and not any(STATUS_CELL.match(c) for c in cells[1:]):
        return None  # another table's row
    cells += [""] * (4 - found)  # a row with a cell missing still has its Date and its Idea
    extra = max(found - 5, 0)
    order = [2, 2 + extra, *range(3, 2 + extra)] if extra else [*range(2, found - 1), *([1] if found < 5 else [])]
    at = next((i for i in order if STATUS_CELL.match(cells[i])), 2)
    date, idea = cells[0], " | ".join(cells[1:at])
    if at == 1 and not dated:
        date, idea = "", cells[0]  # the Date was left out, not the Idea
    fault = ""
    if found != 5:
        fault = f"{found} cells instead of 5 ({'a pipe inside a cell?' if found > 5 else 'a cell missing?'})"
    elif at != 2:
        fault = "its Status is the fourth cell, not the third (a pipe inside the Idea and no Note, or the Status and the Domain swapped?)"
    return date, idea, cells[at], cells[at + 1], " | ".join(cells[at + 2:]), fault


def read_explored(path, notes=None):
    """Read which domains earlier runs explored, as ({domain: ledger rows}, other text).

    A ledger is a markdown table whose fourth column is the domain, with several domains separated
    by semicolons in a "scanned" row. Matching that column, rather than the whole text, keeps a
    domain that a note merely mentions from being skipped. A row with a pipe inside a cell has more
    than five cells, and one with a cell missing has fewer: its domain is taken from the cell after
    its Status (ledger_cells), and notes, when given, gets a line naming every row that isn't five
    cells with the Status third, so the person can repair them. A file with no such table is
    matched as plain text, as before.
    """
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, ""  # no ledger yet: nothing to avoid
    explored, odd = {}, []
    for number, line in enumerate(text.splitlines(), 1):
        row = ledger_cells(line)
        if not row:
            continue
        if row[5]:
            odd.append(number)
        for domain in row[3].split(";"):
            # A cell that isn't a pool domain (the person's own domain) is kept under its own text; it matches nothing.
            for key in pool_domains_in(domain) or (normalize(domain),):
                if key:
                    explored[key] = explored.get(key, 0) + 1
    if odd and notes is not None:
        shown = ", ".join(map(str, odd[:8])) + (f" and {len(odd) - 8} more" if len(odd) > 8 else "")
        notes.append(f"{len(odd)} ledger row{'' if len(odd) == 1 else 's'} (line{'' if len(odd) == 1 else 's'} {shown}) "
                     f"{'does' if len(odd) == 1 else 'do'}n't have the table's five cells in their places (a pipe inside a cell, a cell "
                     "missing, or two cells swapped), so the domain was taken from the cell after the Status, where there is one; "
                     "ledger_index.py names each such row")
    return (explored, "") if explored else ({}, text.lower())


# An Idea cell that judges an earlier idea again, "Name (re-vet 2026-01-05): ...": no scan ran in its domain that day.
JUDGED_AGAIN = re.compile(r"^[^:(]* \((?:re-vet|vetted|promoted)\b")


def explored_only_before(path, day):
    """The domains that runs explored only before day (YYYY-MM-DD), as the keys read_explored uses.

    Earlier runs looked in those domains for a different kind of idea (before 2026-11-25, one whose
    revenue could rest on hosted plans), so for an idea whose product is its data they are places
    nobody has looked. Three kinds of row keep a domain out of the set. A row dated on or after the
    day means it was explored since, unless the row only judges an earlier idea again (a re-vet or
    a promotion), since no scan ran for that. A row whose date can't be read counts as recent. And
    a selected row, whatever its date, means the domain already holds an idea that passed: a second
    one for the same users is more likely a near-variant than a find.
    """
    # Read the day the way main() checks it. Since Python 3.11 fromisoformat also takes "20261125" and "2026-W48-3":
    # split on "-", the first compared as later than every row and the second was not a number at all.
    limit = datetime.date.fromisoformat(day)
    limit = (limit.year, limit.month, limit.day)
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    older, kept = set(), set()
    for line in text.splitlines():
        row = ledger_cells(line)
        if not row:
            continue
        dated = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", row[0])
        before = bool(dated) and tuple(map(int, dated.groups())) < limit
        selected = row[2].strip().lower() == "selected"
        again = bool(JUDGED_AGAIN.match(row[1]))
        for domain in row[3].split(";"):
            for key in pool_domains_in(domain) or (normalize(domain),):
                if not key:
                    continue
                if selected or not (before or again):
                    kept.add(key)
                elif before:
                    older.add(key)
    return older - kept


# The copy-rule tags a ledger note can open with. A row that carries none of them doesn't say which rule judged it.
COPY_TAGS = ("fork risk scored;", "data product;", "copies help;", "private source;", "free for most;", "copies tolerated;")
# The workflow wrote its "scanned" rows without rule tags until the change that made the data rule an opt-in, so such a
# row's rule is read from its date: from this day on, a scan with no tags ran under the data rule. Before it, hosted
# plans could carry an idea, as they can now.
UNTAGGED_SCANS_UNDER = {"data product;": "2026-11-25"}


def scan_ran_under(tag, row):
    """Whether a "scanned" row that carries no rule tag was written by a run under tag's rule, going by its date."""
    since = UNTAGGED_SCANS_UNDER.get(tag)
    note = row[4].lower()
    if not since or row[2].strip().lower() != "scanned" or any(known in note for known in COPY_TAGS):
        return False
    dated = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", row[0])
    return bool(dated) and tuple(map(int, dated.groups())) >= tuple(map(int, since.split("-")))


def explored_only_tagged(path, tag):
    """The domains whose every scan carried tag in its ledger note, as the keys read_explored uses.

    A ledger note starts with the rules its row was judged under, and "data product;" marks the days
    when a candidate had to be a dataset that a fork couldn't collect again. Runs under that rule
    looked in a domain for data to sell, so for an idea that starts from a problem people pay to
    solve it is a place nobody has looked. As with explored_only_before, a row without the tag
    keeps the domain out of the set (it was explored under another rule), a row that only judges an
    earlier idea again decides nothing, and a selected row keeps the domain out whatever its tags.

    A "scanned" row is the only row a domain has when its scan found nothing, and until the data
    rule became an opt-in the workflow wrote those rows without tags. Such a row counts as tagged
    when its date says the run was under the tag's rule (scan_ran_under): a domain where a run
    looked for a dataset and found none is exactly one nobody has searched for a problem.
    """
    wanted = tag.strip().lower()
    try:
        text = Path(path).read_text(encoding="utf-8")
    except FileNotFoundError:
        return set()
    tagged, kept = set(), set()
    for line in text.splitlines():
        row = ledger_cells(line)
        if not row:
            continue
        has = wanted in row[4].lower() or scan_ran_under(wanted, row)
        selected = row[2].strip().lower() == "selected"
        again = bool(JUDGED_AGAIN.match(row[1]))
        for domain in row[3].split(";"):
            for key in pool_domains_in(domain) or (normalize(domain),):
                if not key:
                    continue
                if selected or not (has or again):
                    kept.add(key)
                elif has:
                    tagged.add(key)
    return tagged - kept


def draw_domains(rng, n, pool, explored=None, avoid_text="", excluded=(), scale="any", earlier=()):
    """Pick n distinct domains, rotating through weighted pools so a mixed draw spans them.

    Returns (picks, notes). Each pick is (domain, pool, explored before). Unexplored domains at the requested scale
    come first, then, for scale xl only, unexplored ones at scale large (WIDER: a draw never reaches
    the long tail unless scale is "any"). Only when no pool has an unexplored domain left at those
    scales are explored ones drawn again, the least explored first, since one scan covers one job and
    one shift in a domain and leaves the rest of it unexplored. Excluded domains are never drawn.

    earlier holds the domains that only older runs explored (explored_only_before, explored_only_tagged). At each scale they
    come right after the unexplored ones, before the draw widens to a smaller market, and they are
    marked as explored before, so a scan reads what was proposed there and looks elsewhere.
    """
    explored = explored or {}
    earlier = set(earlier)
    notes = []
    wanted, excluded = list(excluded), set()
    for value in wanted:
        found = pool_domains_in(value)
        excluded.update(found)
        if not found and normalize(value):
            notes.append(f'--exclude "{value}" names no domain in the pools, so it excluded nothing')
    pool_names = list(POOLS) if pool == "all" else [pool]

    def times_explored(domain):
        key = normalize(domain)
        return explored.get(key, 0) or (1 if avoid_text and key in avoid_text else 0)

    fresh, again, widened = {}, {}, {}
    for name in pool_names:
        allowed = [d for d in POOLS[name] if normalize(d) not in excluded]
        fresh[name], taken = [], set()
        for tier in WIDER[scale]:
            in_tier = [d for d in allowed if d not in taken and (tier == "any" or d in TIERS[tier])]
            tiered = [d for d in in_tier if not times_explored(d)]
            rng.shuffle(tiered)
            stale = [d for d in in_tier if times_explored(d) and normalize(d) in earlier]
            rng.shuffle(stale)
            tiered += stale
            if tier != scale:
                widened[name] = set(tiered)
            fresh[name] += tiered
            taken.update(tiered)
        repeat = [d for d in allowed if (scale == "any" or d in TIERS[scale]) and times_explored(d) and d not in taken]
        rng.shuffle(repeat)
        again[name] = sorted(repeat, key=times_explored)

    # Spread each pool's slots evenly through the rotation, with ties broken at random, so that any
    # prefix of a draw (a round of eight, a narrow round of four, a quick draw of six) keeps roughly the weighted mix.
    order = [name for _, _, name in sorted(
        ((k + 0.5) / POOL_WEIGHTS[name], rng.random(), name) for name in pool_names for k in range(POOL_WEIGHTS[name]))]
    had_fresh = {name: bool(fresh[name]) for name in pool_names}
    picks = []
    for queues in (fresh, again):
        while len(picks) < n and any(queues.values()):
            for name in order:
                if queues[name] and len(picks) < n:
                    picks.append((queues[name].pop(0), name))

    for name in pool_names:
        mine = [d for d, p in picks if p == name]
        if not mine and not had_fresh[name] and again[name] and len(pool_names) > 1:
            # Say so: the mix the person expects (about 6 business, 3 consumer, 2 public, 1 developer in 12) no longer holds.
            notes.append(f"{name}: nothing unexplored is left at scale {' or '.join(WIDER[scale])}, so its slots went to the "
                         f"other pools; --pool {name} draws its explored domains again")
        elif had_fresh[name] and len(pool_names) > 1:
            # Its slots are its turns in the first n places of the rotation: what it draws when no pool runs out.
            # A pool with unexplored domains left takes every one of them, so drawing fewer means it ran out.
            lost = sum(order[i % len(order)] == name for i in range(n)) - len(mine)
            if lost > 0:
                notes.append(f"{name}: its unexplored domains at scale {' or '.join(WIDER[scale])} ran out during the draw, so "
                             f"{lost} of its slots went to the other pools")
        wider = [d for d in mine if d in widened.get(name, ())]
        revisited = [d for d in mine if times_explored(d) and normalize(d) in earlier]
        repeats = [d for d in mine if times_explored(d) and normalize(d) not in earlier]
        if revisited:
            notes.append(f"{name}: {len(revisited)} explored only by older runs {'is' if len(revisited) == 1 else 'are'} drawn again "
                         f"({', '.join(revisited)})")
        if wider:
            notes.append(f"{name}: no unexplored domain was left at scale {scale}, so {len(wider)} came from "
                         f"scale large ({', '.join(wider)})")
        if repeats:
            notes.append(f"{name}: every domain at scale {scale} was explored before, so {len(repeats)} explored "
                         f"before are drawn again, least explored first ({', '.join(repeats)})")
    if len(picks) < n:
        notes.append(f"only {len(picks)} of the {n} territories asked for could be drawn: the pool has no more "
                     f"domains at scale {scale}")
    return [(d, p, bool(times_explored(d))) for d, p in picks], notes


def sample_cycling(rng, items, n):
    """Sample n items without repeats until the list runs out, then start over."""
    out = []
    while len(out) < n:
        out.extend(rng.sample(items, min(len(items), n - len(out))))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n", type=int, default=5, help="number of territories (default 5)")
    parser.add_argument("--pool", choices=["all", *POOLS], default="all", help="where domains come from (default all, weighted toward business)")
    parser.add_argument("--scale", choices=["any", "large", "xl"], default="xl",
                        help="xl (the default): only domains with roughly 60,000+ businesses or 1,000,000+ people; "
                             "large: roughly 20,000+ businesses or 200,000+ people; any: the long tail too")
    parser.add_argument("--domain", help="fix the domain to this value; the job and shift (and the data, under an opt-in copy rule) still vary")
    parser.add_argument("--copy-rule", choices=["risk", "data", "help", "private"], default="risk",
                        help="risk (the default) or private (private source): a territory is a domain, a job, and a shift; data or help: "
                             "the run is under data is the product or copies help, so each territory also carries a kind of data, "
                             "and its job is one that needs data")
    parser.add_argument("--avoid-file", help="text file such as the idea ledger; domains it mentions are skipped")
    parser.add_argument("--revisit-before", metavar="YYYY-MM-DD",
                        help="with --avoid-file: a domain that runs explored only before this day, and that holds no selected "
                             "idea, is drawn again, after the unexplored domains at its scale, and marked as explored before")
    parser.add_argument("--revisit-tag", metavar="TAG",
                        help='with --avoid-file: a domain whose every ledger row carries this tag in its note (such as "data product;"), '
                             "and that holds no selected idea, is drawn again, after the unexplored domains at its scale, and marked as explored before")
    parser.add_argument("--exclude", action="append", default=[], metavar="DOMAIN",
                        help="skip this domain too (repeatable), e.g. ones already drawn this run")
    parser.add_argument("--seed", type=int, help="random seed, to reproduce a draw")
    parser.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = parser.parse_args()

    if args.n < 1:
        parser.error("--n must be at least 1")
    if args.revisit_before:
        try:
            datetime.date.fromisoformat(args.revisit_before)
        except ValueError:
            parser.error("--revisit-before takes a day as YYYY-MM-DD")
    if args.revisit_before and not args.avoid_file:
        parser.error("--revisit-before needs --avoid-file")
    if args.revisit_tag is not None and not args.revisit_tag.strip():
        parser.error('--revisit-tag takes the tag as it stands in a ledger note, such as "data product;"')
    if args.revisit_tag and not args.avoid_file:
        parser.error("--revisit-tag needs --avoid-file")

    seed = args.seed if args.seed is not None else random.SystemRandom().randrange(10**9)
    rng = random.Random(seed)

    notes = []
    explored, avoid_text = read_explored(args.avoid_file, notes) if args.avoid_file else ({}, "")

    if args.avoid_file and not Path(args.avoid_file).exists():
        # Say where it looked: a relative path run from the wrong directory looks just like a first run.
        notes.append(f"no ledger at {Path(args.avoid_file).resolve()}, so no domains were avoided")
    if args.domain:
        domains = [(args.domain, "user", False)] * args.n
    else:
        earlier = set(explored_only_before(args.avoid_file, args.revisit_before)) if args.revisit_before else set()
        if args.revisit_tag:
            earlier |= explored_only_tagged(args.avoid_file, args.revisit_tag)
        domains, more = draw_domains(rng, args.n, args.pool, explored, avoid_text, args.exclude, args.scale, earlier)
        notes += more
    for note in notes:
        print(f"note: {note}", file=sys.stderr)
    with_data = args.copy_rule in ("data", "help")
    jobs = sample_cycling(rng, DATA_JOBS if with_data else JOBS, len(domains))
    shifts = sample_cycling(rng, SHIFTS, len(domains))
    data = sample_cycling(rng, DATA, len(domains))

    territories = [
        {"domain": domain, "pool": pool, "job": job, "shift": shift, **({"data": kind} if with_data else {}), **({"explored": True} if again else {})}
        for (domain, pool, again), job, shift, kind in zip(domains, jobs, shifts, data)
    ]

    if args.json:
        json.dump({"seed": seed, "scale": "user" if args.domain else args.scale, "copy_rule": args.copy_rule, "notes": notes,
                   "territories": territories}, sys.stdout, indent=2)
        print()
        return

    print(f"Territories to explore (random seed {seed}, scale {args.scale}):\n")
    for i, t in enumerate(territories, 1):
        print(f"{i}. Domain: {t['domain']}  [{t['pool']}{', explored before' if t.get('explored') else ''}]")
        print(f"   Job:    {t['job']}")
        print(f"   Shift:  {t['shift']}" + ("" if with_data else "\n"))
        if with_data:
            print(f"   Data:   {t['data']}\n")
    if with_data:
        print("These are places to look, not requirements. The data is a starting point: any data the")
        print("product would be first to hold, and that passes the fork test, will do.")
    else:
        print("These are places to look, not requirements. Start from what people there already pay for")
        print("or lose hours to, and only then say what the product is.")
    print("Record each territory's domain in the ledger so later draws move on.")
    print(f"Reproduce this draw with --seed {seed}.")


if __name__ == "__main__":
    main()
