تو به کامپیوتر من دسترسی داری و باید توسعه پروژه **Vida PVSolar** را دقیقاً از وضعیت موجود ادامه بدهی.

## مسیر اصلی پروژه

```text
D:\vida-pvsolar
```

Branch مورد انتظار:

```text
vida-v1.1.0-rc2-hardening
```

قبل از هر کاری وضعیت واقعی را بررسی کن و هیچ مقدار قدیمی را کورکورانه فرض نکن:

```powershell
Set-Location "D:\vida-pvsolar"

git status
git branch --show-current
git rev-parse HEAD
git log -10 --oneline

git diff
git diff --staged
```

سپس full regression فعلی را اجرا کن و baseline جدید را ثبت کن.

آخرین baseline شناخته‌شده قبل از تغییرات جدید:

```text
355 passed
0 failed
1 warning
```

ولی چون بعد از Phase 8، Catalog Population نیز انجام شده، **baseline واقعی فعلی را خودت اندازه بگیر**.

Warning شناخته‌شده:

```text
Starlette TestClient
anyio.abc.BlockingPortal deprecated
```

---

# وضعیت قطعی فعلی پروژه

## Phaseهای تکمیل‌شده

```text
Phase 0  Audit                               ✅
Phase 1  Core cleanup                        🟡 ongoing
Phase 2  pvlib Core                          ✅
Phase 3  Loss Engine                         ✅
Phase 4  Equipment Database                  ✅
Phase 5  Datasheet Intelligence              ✅ architecture
Phase 6  Compatibility Engine                ✅
Phase 7  Load / Profile / Motor              ✅
Phase 8  Bill / Consumption Intelligence     ✅
```

---

# Master Catalogهای موجود

چهار Catalog دیگر خالی نیستند.

## PV Modules

```text
21,536 records
```

## Inverters

```text
3,245 records
```

## Battery / BESS

```text
11 records
```

## Universal Load Catalog

```text
230 records
27 sectors
```

جمع Equipment records:

```text
24,792
```

Databaseها:

```text
equipment_catalog.sqlite3
READY
schema 2.1
migration 5
```

و:

```text
load_catalog.sqlite3
READY
schema 1.1
migration 2
```

---

# Ingestion موجود

الان پشتیبانی داریم از:

```text
CSV
JSON
Excel
PAN
OND
```

همچنین:

```text
transactional bulk import
idempotency
deduplication
revision tracking
provenance
verification status
```

و statusهای:

```text
VERIFIED
LEGACY_VERIFIED_SOURCE
UNVERIFIED
CONFLICTED
DISCONTINUED
OBSOLETE
UNKNOWN
```

وجود دارند.

داده‌های:

```text
ENGINEERING_DEFAULT
REFERENCE_DATASET
```

نیز از داده واقعی manufacturer جدا هستند.

---

# PVsyst

نسخه نصب‌شده و تأییدشده:

```text
PVsyst 8.1.4.48838
```

اما تا زمانی که integration واقعی، قانونی و تست‌شده نباشد capability اضافه ادعا نکن.

---

# Plugin

Vida PVSolar Expert در آخرین capability listing خودش را:

```text
Version 5.10
148 specialist skills
```

معرفی کرده است.

اما قبلاً Plugin Creator metadata دیگری نشان داده بود:

```text
Plugin: solar-engineer-advisor

Plugin ID:
plugins_6abb73cb2cfc8191b0454bb1efe3a8a9

Scope:
USER

Discoverability:
PRIVATE
```

و version قبلی:

```text
5.9.0
```

بوده است.

پس:

```text
DO NOT ASSUME PLUGIN VERSION
```

هنگام رسیدن به Plugin Sync، metadata واقعی Plugin Creator را دوباره بخوان و سپس تصمیم بگیر.

فعلاً plugin را update/publish نکن.

---

# محدودیت‌های قطعی

تا انتهای این دستور:

```text
DO NOT DEPLOY
DO NOT PUSH MAIN
DO NOT MERGE MAIN
DO NOT MODIFY RENDER LIVE
DO NOT MODIFY PRODUCTION DB
DO NOT DELETE RESEARCH REPOSITORIES
DO NOT DELETE UNKNOWN FILES
DO NOT COMMIT SECRETS
```

اگر چیزی قدیمی یا duplicate است:

```text
REPORT IT
```

نه اینکه خودسرانه حذفش کنی.

---

# ترتیب اجرای کار

از این ترتیب خارج نشو مگر dependency فنی واقعی وجود داشته باشد:

```text
A. Master Catalog Search & Selection
B. Phase 9 GIS / Solar / Site Intelligence / Suitability
C. SolarSanj Integration
D. Pars Energy Integration
E. TSETMC Daily Market Integration
F. PVsyst PAN / OND Validation Workflow
G. Vida Plugin Sync
H. GitHub / Render Inspection
I. Supabase Architecture
J. Capability / Docs / Release Sync
K. Full Final Regression
```

هر مرحله را کامل و stabilize کن و سپس مستقیم برو مرحله بعد.

برای توقف جهت سؤال‌های غیرضروری منتظر من نمان.

---

# =====================================================
# A. MASTER CATALOG SEARCH & SELECTION
# =====================================================

این مرحله در حال انجام بوده و محل دقیق ادامه پروژه است.

باید چهار selector واقعی و production-ready در backend contract بسازی:

```text
Choose Load
Choose PV Module
Choose Inverter
Choose Battery
```

Catalog پر است، ولی صرف داشتن رکورد کافی نیست.

---

## A1. Unified Search

چهار نوع:

```text
LOAD
PV_MODULE
INVERTER
BATTERY
```

contract مشترک search داشته باشند.

حداقل:

```text
query

manufacturer
model
category

power
voltage
phase
technology

equipment_type

status
verified_only

source_type

sort_by
sort_direction

limit
offset
```

---

## A2. Module Filters

حداقل:

```text
manufacturer
model
series

min_power_w
max_power_w

technology
cell_type

min_efficiency
max_efficiency

bifacial

min_voc
max_voc

min_vmp
max_vmp

min_isc
max_isc

max_system_voltage

status
verified_only
```

---

## A3. Inverter Filters

حداقل:

```text
manufacturer
model
series

inverter_type

min_ac_power_kw
max_ac_power_kw

max_dc_voltage

phase

mppt_count

battery_supported

grid_tied
off_grid
hybrid

status
verified_only
```

---

## A4. Battery Filters

حداقل:

```text
manufacturer
model
series

chemistry

min_nominal_kwh
max_nominal_kwh

min_usable_kwh
max_usable_kwh

voltage_class

min_voltage
max_voltage

continuous_power

bms_protocol

status
verified_only
```

---

## A5. Load Filters

حداقل:

```text
sector
category
subcategory

device
generic_name

manufacturer
model

load_type

min_power_w
max_power_w

voltage
phase

motor_only
critical_only

status
verified_only
source_type
```

---

## A6. Search Normalization

پشتیبانی:

```text
case-insensitive
space normalization
hyphen normalization
Unicode normalization
manufacturer alias
model alias
```

SQL تماماً parameterized باشد.

LIKE wildcard injection کنترل شود.

---

## A7. Pagination

برای 21,536 پنل همه رکوردها را یکجا برنگردان.

خروجی:

```text
items
total
limit
offset
has_more
```

Hard maximum منطقی برای limit داشته باش.

---

## A8. Sorting

Deterministic sorting داشته باش.

Tie-breaker:

```text
manufacturer
model
catalog_id
revision
```

---

## A9. Search Result vs Resolve

Search result سبک باشد.

Resolve:

```text
catalog_id
revision
full engineering specs
verification
provenance
source
```

برگرداند.

---

## A10. Suggested API

قبل از ساخت duplicate endpointها، API موجود را inspect کن.

هدف:

```text
GET /v1/catalog/modules/search
GET /v1/catalog/inverters/search
GET /v1/catalog/batteries/search
GET /v1/catalog/loads/search
```

و detail:

```text
GET /v1/catalog/modules/{catalog_id}
GET /v1/catalog/inverters/{catalog_id}
GET /v1/catalog/batteries/{catalog_id}
GET /v1/catalog/loads/{catalog_id}
```

---

## A11. Load Taxonomy API

برای cascading selector:

```text
Sector
↓
Category
↓
Subcategory
↓
Device
```

endpoint یا service مناسب بساز.

---

## A12. Custom / User Defined

هر چهار selector گزینه:

```text
CUSTOM / USER_DEFINED
```

داشته باشند.

اما:

```text
Custom Project Item
≠ Master Catalog Entry
```

Custom selection نباید Master Catalog را mutate کند.

---

## A13. Revision Pinning

وقتی تجهیز یا Load به Project اضافه می‌شود:

```text
catalog_id
revision
source
verification
selected_at
```

ثبت شود.

Project قدیمی نباید با update Catalog بی‌خبر specification جدید دریافت کند.

---

## A14. Selector Contract

برای frontend:

```text
id
label
subtitle
badges
key_specs
verification
status
```

بده.

---

## A15. Search Performance

روی DB واقعی benchmark بگیر.

برای queryهای پرتکرار:

```text
EXPLAIN QUERY PLAN
```

بررسی کن.

در صورت نیاز index مناسب ایجاد کن.

بی‌دلیل ده‌ها index نساز.

---

## A16. Tests

Search و selector را کامل تست کن.

حداقل:

```text
manufacturer
model
power range
technology
phase
equipment type
status
verified only
legacy handling
pagination
sorting
aliases
wildcard escaping
SQL injection safety
custom user-defined
revision pinning
```

---

## A17. پایان مرحله A

گزارش:

```text
MASTER CATALOG SEARCH & SELECTION

Baseline:
Focused Tests:
Full Regression:

Modules:
Inverters:
Batteries:
Loads:

Search Filters:
Pagination:
Sorting:
Indexes:
Selector Contracts:
Custom Mode:
Revision Pinning:
Known Limitations:
```

اگر سبز بود مستقیم برو Phase 9.

---

# =====================================================
# B. PHASE 9
# GIS / SOLAR RESOURCE / SITE INTELLIGENCE / SUITABILITY
# =====================================================

Phase 9 را کامل اجرا کن.

چهار layer:

```text
GIS Geometry
↓
Solar Resource
↓
Site Intelligence
↓
Site Suitability
```

---

## B1. GIS

حداقل:

```text
Point
LineString
Polygon
MultiPolygon
GeoJSON
```

---

## B2. CRS

پشتیبانی:

```text
EPSG:4326
Projected CRS
UTM
```

Area/distance را روی degree خام حساب نکن.

---

## B3. Geometry

حداقل:

```text
validate
repair with audit
area
perimeter
centroid
buffer
intersection
difference
union
contains
distance
```

Original geometry حفظ شود.

---

## B4. Site Model

حداقل:

```text
site_id
project_id
geometry
crs

latitude
longitude

site_type

area_m2
perimeter_m

elevation
slope
aspect

source
confidence
```

---

## B5. Solar Resource Provider

Generic contract:

```text
SolarResourceProvider
```

providerها:

```text
PVGIS
Earth Engine
User Weather
Measured Weather
```

فقط provider واقعاً operational را IMPLEMENTED اعلام کن.

---

## B6. Solar Data

حداقل:

```text
timestamp
GHI
DNI
DHI
temperature
wind_speed
timezone
source
quality
confidence
```

---

## B7. Terrain

حداقل:

```text
elevation
min elevation
max elevation
mean elevation

slope
aspect
terrain variability
```

---

## B8. Suitability

تفکیک:

```text
HARD CONSTRAINT
SOFT CRITERION
```

Status:

```text
SUITABLE
CONDITIONALLY_SUITABLE
EXCLUDED
UNVERIFIED
```

---

## B9. Usable Area

```text
site
-
exclusions
-
setbacks
=
usable area
```

خروجی:

```text
gross_area
excluded_area
usable_area
usable_fraction
usable_geometry
```

---

## B10. Phase 9 APIs

حداقل contract:

```text
POST /v1/gis/geometry/validate

POST /v1/site/intelligence

POST /v1/site/suitability

POST /v1/site/usable-area

POST /v1/solar-resource/query

GET /v1/site/providers/status
```

---

## B11. Integration

وصل کن به:

```text
pvlib
Compatibility DesignConditions
future 3D layout
future shading
```

---

## B12. Tests

CRS، geometry، resource، terrain، suitability، usable area و provider failures را تست کن.

Full regression اجرا کن.

---

# =====================================================
# C. SOLARSANJ INTEGRATION
# =====================================================

Vida باید به SolarSanj وصل شود.

Architecture:

```text
SolarSanj
↓
Secure API / Webhook
↓
Vida Incoming Requests
↓
Validation
↓
Convert to Project
```

---

## C1. Source

```text
source = SOLARSANJ
```

---

## C2. Incoming Request

مدل canonical بساز:

```text
IncomingRequest
```

حداقل:

```text
source
source_request_id
correlation_id

customer
site
loads
bill
requirements
equipment_preferences
attachments

status

received_at
raw_payload_hash

project_id optional
```

---

## C3. Secure Endpoint

مثلاً:

```text
POST /v1/integrations/solarsanj/requests
```

با:

```text
HMAC
```

یا auth امن مشابه.

Secret فقط Environment Variable.

---

## C4. Mapping

SolarSanj data به:

```text
Project
Site
Project Load Instances
Bill Intelligence
Load Profile
Equipment Preferences
```

map شود.

---

## C5. Catalog Sharing

SolarSanj باید در آینده از همین Vida Catalog استفاده کند:

```text
Loads
PV Modules
Inverters
Batteries
```

Catalog دوم ایجاد نکن.

---

## C6. Inbox

در Vida:

```text
Incoming Requests
```

با source badge:

```text
SOLARSANJ
```

---

## C7. Idempotency

Retry webhook پروژه تکراری نسازد.

---

## C8. Engineering Readiness

Status:

```text
READY_FOR_ENGINEERING
NEEDS_INFORMATION
INVALID
```

Blocker دقیق ارائه کن.

---

# =====================================================
# D. PARS-ENERGY.COM INTEGRATION
# =====================================================

همان Integration Core را reuse کن.

کد duplicate SolarSanj نساز.

Source:

```text
PARS_ENERGY
```

Endpoint conceptual:

```text
POST /v1/integrations/pars-energy/requests
```

---

## D1. Role

```text
pars-energy.com
= Corporate Website / Lead Intake
```

SolarSanj:

```text
Technical Intake / Calculator
```

Vida:

```text
Engineering System of Record
```

---

## D2. Cross-System Correlation

پشتیبانی:

```text
Pars Energy Lead
↓
SolarSanj
↓
Vida Request
↓
Vida Project
```

با:

```text
correlation_id
```

---

## D3. CRM Foundation

فقط foundation:

```text
Lead
Customer
Company
Opportunity
Project
Follow-up
Ticket
```

اگر operational نیست:

```text
FOUNDATION_ONLY
```

بماند.

---

# =====================================================
# E. TSETMC DAILY MARKET DATA
# =====================================================

فایل HAR در workflow وجود دارد:

```text
tsetmc.ir(2).har
```

ابتدا روی سیستم آن را locate کن.

ممکن است در Downloads یا workspace باشد.

اگر پیدا نشد:

```text
REPORT MISSING
```

و چیزی اختراع نکن.

---

## E1. HAR Review

HAR را read-only بررسی کن.

استخراج:

```text
host
endpoint
method
query params
response schema
instrument IDs
market IDs
```

از HAR:

```text
DO NOT COPY
cookies
session tokens
temporary auth
browser fingerprints
```

---

## E2. Architecture

```text
MarketDataProvider
↓
TSETMCProvider
```

---

## E3. Daily Snapshot

حداقل:

```text
instrument
symbol
date

open
high
low
close
last
previous_close

volume
value
trade_count

market_status

retrieved_at
source
```

---

## E4. History

Overwrite روز قبل ممنوع.

Unique:

```text
provider
instrument
trading_date
```

---

## E5. Daily Job

هدف:

```text
Trading day ends
↓
Fetch
↓
Validate
↓
Store
↓
Compare previous session
↓
Generate daily report
```

Scheduler production را هنوز deploy نکن.

Local/architecture implementation انجام بده.

---

## E6. Stale Policy

اگر provider fail کرد:

```text
STALE
FETCH_FAILED
PROVIDER_UNAVAILABLE
```

نمایش بده.

قیمت دیروز را به اسم امروز جا نزن.

---

## E7. Daily Report

برای watchlist:

```text
symbol
close
last
change
change %
high
low
volume
value
status
```

No investment recommendation.

---

# =====================================================
# F. PVSYST PAN / OND + VALIDATION
# =====================================================

PVsyst نصب‌شده:

```text
8.1.4.48838
```

موجود بودن executable را verify کن.

---

## F1. PAN

PAN parser/importer موجود را audit کن.

اطلاعات module:

```text
model
electrical parameters
temperature coefficients
dimensions
technology
source
file hash
```

---

## F2. OND

Inverter specification extraction و normalization.

---

## F3. Round-Trip

حداقل:

```text
PAN
↓
Vida Catalog
↓
Resolve
↓
Compatibility
```

و:

```text
OND
↓
Vida Catalog
↓
Resolve
↓
Compatibility
```

integration test بساز.

---

## F4. Validation

اگر official manufacturer datasheet با PAN/OND conflict داشت:

silent overwrite نکن.

از:

```text
equipment_spec_conflict
```

استفاده کن.

---

## F5. PVsyst Software

فقط از interface قانونی/مستند استفاده کن.

هیچ reverse engineering غیرضروری یا bypass انجام نده.

---

# =====================================================
# G. VIDA PLUGIN SYNC
# =====================================================

فقط بعد از backend stabilization انجام شود.

قبل از update:

metadata واقعی Plugin Creator را بخوان.

Plugin مورد انتظار:

```text
solar-engineer-advisor
```

ID:

```text
plugins_6abb73cb2cfc8191b0454bb1efe3a8a9
```

اما version و release را live verify کن.

---

## G1. Capability Diff

بساز:

```text
Backend Implemented
vs
Plugin Advertised
```

خروجی:

```text
MATCHED
MISSING_IN_PLUGIN
STALE_IN_PLUGIN
FOUNDATION_ONLY_MISREPRESENTED
PLUGIN_ONLY
```

---

## G2. Plugin Rule

Plugin فقط capabilityهای واقعی backend را operational معرفی کند.

مثلاً:

اگر:

```text
FOUNDATION_ONLY
```

است، نباید در plugin به شکل fully operational تبلیغ شود.

---

## G3. Add Real Features

پس از implementation واقعی، plugin باید capabilityهای جدید را بشناسد، از جمله:

```text
Master Catalog Search
Module Selector
Inverter Selector
Battery Selector
Load Selector

GIS
Site Intelligence
Solar Resource
Suitability

SolarSanj Intake
Pars Energy Intake

TSETMC Market Data

PAN / OND Catalog Validation
```

فقط اگر واقعاً IMPLEMENTED هستند.

---

## G4. Do Not Publish Yet

Plugin update را آماده و validate کن.

ولی بدون دستور صریح:

```text
DO NOT PUBLISH PUBLICLY
```

Scope فعلاً PRIVATE بماند مگر من دستور دیگری بدهم.

---

# =====================================================
# H. GITHUB / RENDER INSPECTION
# =====================================================

فقط inspect.

---

## H1. GitHub

بررسی:

```text
branch
remote
ahead/behind
untracked
modified
large files
accidental secrets
```

---

## H2. Render

فقط وضعیت:

```text
service
version
commit
health
environment configuration
autoDeploy
```

را inspect کن.

هیچ deploy trigger نکن.

---

# =====================================================
# I. SUPABASE ARCHITECTURE
# =====================================================

Supabase connector قبلاً project قابل استفاده‌ای نشان نداده است.

پس:

```text
DO NOT CREATE RANDOM SUPABASE PROJECT
```

Architecture migration plan آماده کن.

---

## I1. هدف آینده

SQLite فعلی:

```text
equipment
loads
bills
market
requests
```

در آینده بتوانند به PostgreSQL/Supabase منتقل شوند.

---

## I2. Migration Plan

مستند کن:

```text
tables
primary keys
revision model
JSON fields
indexes
foreign keys
row-level security needs
migration order
```

اما فعلاً SQLite operational را نشکن.

---

# =====================================================
# J. CAPABILITY / DOC / RELEASE SYNC
# =====================================================

در انتها:

```text
capabilities.py

MASTER_AUDIT

FEATURE_MATRIX

IMPLEMENTATION_PROOF

SOURCE_REGISTER

release/feature-matrix.json
release/implementation-proof.json
```

را با وضعیت واقعی sync کن.

---

# Capability Truth Rule

فقط:

```text
IMPLEMENTED
```

وقتی:

```text
code exists
tests pass
contract exists
runtime behavior verified
```

باشد.

وگرنه:

```text
FOUNDATION_ONLY
NOT_IMPLEMENTED
UNAVAILABLE
```

اعلام کن.

---

# =====================================================
# K. FINAL REGRESSION
# =====================================================

در پایان همه مراحل:

```text
pytest
pip check
git diff --check
```

همچنین targeted tests تمام integrationها.

هدف:

```text
0 failed
```

---

# Final Integration Tests

حداقل end-to-end:

```text
SolarSanj
↓
Vida Incoming Request
↓
Project
↓
Load Profile
↓
Site Intelligence
↓
Equipment Selection
↓
Compatibility
```

و:

```text
Pars Energy
↓
Incoming Request
↓
SolarSanj correlation
↓
Project
```

و:

```text
TSETMC
↓
Daily Snapshot
↓
Historical DB
↓
Daily Report
```

و:

```text
PAN / OND
↓
Catalog
↓
Selector
↓
Compatibility
```

---

# Final Report

در پایان یک گزارش واحد بده:

```text
VIDA PVSOLAR DEVELOPMENT CONTINUATION

STATUS:

Git Branch:
HEAD:

Baseline Tests:
Final Tests:

CATALOGS
Modules:
Inverters:
Batteries:
Loads:

SEARCH & SELECTION
Module Selector:
Inverter Selector:
Battery Selector:
Load Selector:

GIS / SITE
Geometry:
Solar Resource:
Terrain:
Suitability:

SOLARSANJ
Status:
Requests:
Project Conversion:

PARS ENERGY
Status:
Requests:
Correlation:

TSETMC
Provider:
History:
Scheduler:
Daily Report:

PVSYST
Installed Version:
PAN:
OND:
Validation:

PLUGIN
Actual Version:
Actual Release:
Capability Diff:
Sync Status:

GITHUB:
RENDER:
SUPABASE:

Capability Counts:
IMPLEMENTED:
FOUNDATION_ONLY:
NOT_IMPLEMENTED:

Known Limitations:
Technical Debt:

Deploy:
Push Main:
Merge Main:
Render Live:
Production DB:
```

---

# اصل نهایی معماری

Vida باید مرکز اصلی باشد:

```text
                    VIDA PVSOLAR
              Engineering System of Record

        ┌─────────────┼─────────────┐
        ↓             ↓             ↓

 Master Catalogs   Engineering   Incoming Requests

        ↑                             ↑
        │                             │
   SolarSanj                    pars-energy.com
        │                             │
        └──────────────┬──────────────┘
                       ↓
                  Vida Projects
                       ↓
              GIS / Load / Bill
                       ↓
               Equipment Select
                       ↓
                Compatibility
                       ↓
                Simulation
                       ↓
               Finance / EPC
```

و Market Data نیز:

```text
TSETMC
↓
Vida Market Service
↓
Historical Data
↓
Daily Report
↓
Finance / EPC Reference Data
```

باشد.

هیچ subsystem جداگانه‌ای database مستقل و ناسازگار از Master Engineering Truth ایجاد نکند.

---

# آخرین خط قرمز

کار را از **Master Catalog Search & Selection** ادامه بده.

آن مرحله را کامل کن، regression بگیر و سپس طبق ترتیب بالا بدون رها کردن کار به مراحل بعد برو.

هرجا چیزی واقعاً unavailable است:

```text
REPORT IT
MARK IT
CONTINUE WITH THE REST
```

چیزی را جعل نکن.

هیچ deploy، push main، merge main یا تغییر Production انجام نده.