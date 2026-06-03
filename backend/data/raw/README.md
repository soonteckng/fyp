# ATS Scorer Validation Test Suite

## Purpose

Each test resume targets a specific weakness in your ATS scoring system. Upload each one through your dashboard at `http://localhost:5000`, then fill in the actual results. We'll calculate accuracy together.

## How to test

1. Start Flask: `python app.py`
2. Open browser: `http://localhost:5000`
3. Upload each resume from this folder
4. For each one, note:
   - **Total ATS score**
   - **Which checks FAILED** (red ✗ in your dashboard)
   - **Which suggestions appeared** (in the Suggestions section)
5. Fill in the "Actual Result" column in the tables below
6. Send the completed tracker back to me

---

## SINGLE-WEAKNESS TESTS (1 per check)

These test ONE specific check while keeping everything else clean. The targeted check should fail, all others should pass.

### Test 01: Missing Email
**File:** `01_missing_email.txt`
**Targets:** `contact_info` check
**Expected to FAIL:** Contact Info (missing email)
**Expected suggestion:** "MISSING CONTACT INFORMATION" (critical)
**Expected score range:** 80-90 (loses ~5 from contact, rest clean)

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 02: Missing Phone
**File:** `02_missing_phone.txt`
**Targets:** `contact_info` check
**Expected to FAIL:** Contact Info (missing phone)
**Expected suggestion:** "MISSING CONTACT INFORMATION" (critical)
**Expected score range:** 80-90

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 03: Missing LinkedIn/GitHub
**File:** `03_missing_linkedin_github.txt`
**Targets:** `contact_info` check
**Expected to FAIL:** Contact Info (missing professional URL)
**Expected suggestion:** "MISSING CONTACT INFORMATION" (critical)
**Expected score range:** 80-90

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 04: Missing Standard Sections
**File:** `04_missing_sections.txt`
**Targets:** `sections` check
**Expected to FAIL:** Sections (uses "ABOUT ME", "WHAT I HAVE DONE", "MY BACKGROUND" instead of standard names)
**Expected suggestion:** "MISSING STANDARD SECTIONS" (critical)
**Expected score range:** 65-75 (loses 10 from sections + may lose related checks)

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 05: Weak Action Verbs
**File:** `05_weak_verbs.txt`
**Targets:** `action_verbs` check
**Expected to FAIL:** Action Verbs (lots of "responsible for", "assisted with", "helped with", "worked on")
**Expected suggestion:** "WEAK ACTION VERBS DETECTED" (important)
**Expected score range:** 75-85

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 06: No Quantification
**File:** `06_no_quantification.txt`
**Targets:** `quantification` check
**Expected to FAIL:** Quantification (zero numbers/metrics/percentages)
**Expected suggestion:** "NO QUANTIFIABLE ACHIEVEMENTS" (important)
**Expected score range:** 75-85

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 07: Too Short
**File:** `07_too_short.txt`
**Targets:** `length` check
**Expected to FAIL:** Length (under 200 words)
**Expected suggestion:** "RESUME TOO SHORT" (important)
**Expected score range:** 60-70 (very short = many checks lose data)

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 08: Too Long
**File:** `08_too_long.txt`
**Targets:** `length` check
**Expected to FAIL:** Length (over 1000 words)
**Expected suggestion:** "RESUME TOO LONG" (minor)
**Expected score range:** 75-85

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 09: Unprofessional Email
**File:** `09_unprofessional_email.txt`
**Targets:** `professional_email` check
**Expected to FAIL:** Professional Email (`cutejessica1999@gmail.com` matches both "cute" prefix AND 4+ digits)
**Expected suggestion:** "EMAIL APPEARS UNPROFESSIONAL" (minor)
**Expected score range:** 85-92

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 10: Vague Dates
**File:** `10_vague_dates.txt`
**Targets:** `date_format` check
**Expected to FAIL:** Date Format (uses "worked there for a few years", "for several years", "for quite a while")
**Expected suggestion:** "INCONSISTENT DATE FORMATS" (minor)
**Expected score range:** 80-88

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 11: Too Many Buzzwords
**File:** `11_too_many_buzzwords.txt`
**Targets:** `buzzwords` check
**Expected to FAIL:** Buzzwords (contains synergy, team player, rockstar, dynamic, passionate, results-oriented, etc.)
**Expected suggestion:** "OVERUSED BUZZWORDS" (minor)
**Expected score range:** 80-88

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

## VARIANT TESTS

### Test 12: Vague Education
**File:** `12_vague_education.txt`
**Targets:** `education_detail` check
**Expected to FAIL:** Education Detail ("Graduated from some university", "A college", no year)
**Expected suggestion:** "EDUCATION SECTION LACKS DETAIL" (important)
**Expected score range:** 75-85

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 13: No Skills Section
**File:** `13_no_skills.txt`
**Targets:** `skills_detail` check
**Expected to FAIL:** Skills Detail (no Skills header anywhere)
**Expected score range:** 65-75 (skills_detail is in Keywords category, 30% weight)

**Note:** Also missing from Sections check (skills is required).

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 14: Sparse Skills
**File:** `14_sparse_skills.txt`
**Targets:** `skills_detail` check (partial fail mode)
**Expected to FAIL:** Skills Detail (has header but only one sentence, no listings)
**Expected suggestion:** "SKILLS SECTION TOO SPARSE" (important)
**Expected score range:** 75-85

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

## COMBINATION TESTS

### Test 15: Critical Combo
**File:** `15_critical_combo.txt`
**Targets:** Multiple - missing email + no quantification + too many buzzwords
**Expected to FAIL:** Contact Info, Quantification, Buzzwords
**Expected suggestions:** 3 (MISSING CONTACT INFO + NO QUANTIFICATION + OVERUSED BUZZWORDS)
**Expected score range:** 65-78

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 16: Quality Combo
**File:** `16_quality_combo.txt`
**Targets:** Multiple - weak verbs + too short + unprofessional email
**Expected to FAIL:** Action Verbs, Length, Professional Email
**Expected suggestions:** 3
**Expected score range:** 55-70

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 17: Disaster (almost everything wrong)
**File:** `17_disaster.txt`
**Targets:** Multiple - almost all checks should fail
**Expected to FAIL:** Many (no proper sections, vague everything, weak verbs, buzzwords, unprofessional email, vague education, etc.)
**Expected suggestions:** 5-7
**Expected score range:** 20-40

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

## CONTROL TESTS (should score high)

### Test 18: Clean Strong
**File:** `18_clean_strong.txt`
**Targets:** All checks should pass
**Expected to FAIL:** None
**Expected suggestions:** 0
**Expected score range:** 88-95

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 19: Clean Average
**File:** `19_clean_average.txt`
**Targets:** Mostly passes, weaker quantification
**Expected to FAIL:** Maybe Quantification (borderline)
**Expected suggestions:** 0-1
**Expected score range:** 80-88

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 20: Perfect
**File:** `20_perfect.txt`
**Targets:** All checks should score full marks
**Expected to FAIL:** None
**Expected suggestions:** 0
**Expected score range:** 92-100

**Actual result:**
- Score: ___
- Failed checks: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

## FILE FORMAT TESTS

### Test 21: PDF With Tables (formatting fail)
**File:** `21_pdf_with_tables.pdf`
**Targets:** `formatting` check (PDF detection)
**Expected to FAIL:** Formatting (multiple tables detected)
**Expected suggestion:** "ATS-UNFRIENDLY FORMATTING DETECTED" (critical)
**Expected score range:** 70-80

**Actual result:**
- Score: ___
- Failed checks: ___
- Tables/images detected: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 22: PDF Clean
**File:** `22_pdf_clean.pdf`
**Targets:** `formatting` check (should pass)
**Expected to FAIL:** None (formatting wise) - maybe minor things
**Expected suggestions:** 0-1
**Expected score range:** 80-90

**Actual result:**
- Score: ___
- Failed checks: ___
- Tables/images detected: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 23: DOCX With Image (formatting fail)
**File:** `23_docx_with_image.docx`
**Targets:** `formatting` check (DOCX detection)
**Expected to FAIL:** Formatting (1 image detected)
**Expected suggestion:** "ATS-UNFRIENDLY FORMATTING DETECTED" (critical)
**Expected score range:** 75-85

**Actual result:**
- Score: ___
- Failed checks: ___
- Tables/images detected: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

### Test 24: DOCX Clean
**File:** `24_docx_clean.docx`
**Targets:** `formatting` check (should pass)
**Expected to FAIL:** None (formatting wise)
**Expected suggestions:** 0-1
**Expected score range:** 80-92

**Actual result:**
- Score: ___
- Failed checks: ___
- Tables/images detected: ___
- Suggestions shown: ___
- Pass/Fail: ___

---

## SUMMARY TABLE (fill after testing all 24)

| Test | Expected Check Fail | System Caught? | False Positives? | Notes |
|------|---------------------|----------------|------------------|-------|
| 01 Missing email | contact_info | ✓ / ✗ | ✓ / ✗ | |
| 02 Missing phone | contact_info | ✓ / ✗ | ✓ / ✗ | |
| 03 No LinkedIn/GitHub | contact_info | ✓ / ✗ | ✓ / ✗ | |
| 04 Missing sections | sections | ✓ / ✗ | ✓ / ✗ | |
| 05 Weak verbs | action_verbs | ✓ / ✗ | ✓ / ✗ | |
| 06 No quantification | quantification | ✓ / ✗ | ✓ / ✗ | |
| 07 Too short | length | ✓ / ✗ | ✓ / ✗ | |
| 08 Too long | length | ✓ / ✗ | ✓ / ✗ | |
| 09 Bad email | professional_email | ✓ / ✗ | ✓ / ✗ | |
| 10 Vague dates | date_format | ✓ / ✗ | ✓ / ✗ | |
| 11 Buzzwords | buzzwords | ✓ / ✗ | ✓ / ✗ | |
| 12 Vague education | education_detail | ✓ / ✗ | ✓ / ✗ | |
| 13 No skills | skills_detail | ✓ / ✗ | ✓ / ✗ | |
| 14 Sparse skills | skills_detail | ✓ / ✗ | ✓ / ✗ | |
| 15 Critical combo | 3 checks | ✓ / ✗ | ✓ / ✗ | |
| 16 Quality combo | 3 checks | ✓ / ✗ | ✓ / ✗ | |
| 17 Disaster | many checks | ✓ / ✗ | ✓ / ✗ | |
| 18 Clean strong | none (control) | N/A | should be 0 | |
| 19 Clean average | none (control) | N/A | should be 0 | |
| 20 Perfect | none (control) | N/A | should be 0 | |
| 21 PDF tables | formatting | ✓ / ✗ | ✓ / ✗ | |
| 22 PDF clean | none (control) | N/A | should be 0 | |
| 23 DOCX image | formatting | ✓ / ✗ | ✓ / ✗ | |
| 24 DOCX clean | none (control) | N/A | should be 0 | |

## Accuracy Calculation

After testing all 24:

**True Positive rate** = (number of expected failures that the system caught) / (total expected failures)

**False Positive rate** = (number of unexpected failures) / (total checks across all resumes)

**Overall verdict accuracy** = (correct verdicts on all checks) / (total checks)

Send the filled tracker back, and I'll do the math + write up findings for your report.
