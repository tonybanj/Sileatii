# Open Questions for the Product Owner

Answer what you can; anything left blank keeps the default in brackets.

## Business & product
1. Product name and domain? [working name "School ERP", repo `school-erp`]
2. Launch market: Nigeria only first, or also Ghana/Kenya in year one? [Nigeria only]
3. Pricing: per student per term, and rough price per tier? [per student per term; you set the figures]
4. Do you already have pilot schools in mind (how many boarding vs day)? [2–3 pilots, at least one mixed boarding]
5. Curricula to support at launch: Nigerian (NERDC), British (IGCSE/A-Level), American? [Nigerian first, British second]
6. Should parents pay a convenience fee on online fee payments, or the school? [school-configurable]

## Tenancy & deployment
7. Will any early school need on-prem (own server) rather than cloud? [cloud only until Phase 9]
8. Data residency: is hosting outside Nigeria acceptable to target schools, or must data stay in-country? [decide with ADR-0018]
9. One login for a parent with children in two different schools on the platform: OK? [yes]

## Finance
10. Who is the accountant who will sign off the school chart of accounts and tax rules? [needed before Phase 2 exit]
11. School fiscal year: session-aligned (Sept–Aug) or calendar (Jan–Dec)? [per tenant; default Sept–Aug]
12. Are most target schools VAT-registered or exempt for tuition? [treat tuition as exempt; confirm with accountant]
13. Do you want the PTA levy held as a liability for the PTA (pass-through) or as school income? [liability]
14. Withhold results for unpaid fees: on by default or off? [off; school opts in]
15. Which gateway first for virtual accounts: Monnify or Paystack? [Monnify reserved accounts, since Paystack onboarding has been slow]

## Academics
16. Default grading scale (A1–F9 WAEC style for SSS, A–F for JSS/Primary)? [yes, editable]
17. Position-in-class on report cards: show, hide, or school option? [school option]
18. CBT: needed in Phase 6 for internal exams only, or also entrance exams? [both]

## Boarding & safety
19. Exeat approval chain: house parent → VP Admin → parent OTP? [yes]
20. Wallet daily limit default for tuck shop? [₦2,000/day, school-editable]
21. Will schools use biometric devices for staff (which brands)? [ZKTeco first]
22. Should emergency mode notify parents automatically, or only after principal confirms? [principal confirms]

## HR
23. Reuse AdhereHR's payroll rules as-is for schools (PAYE, pension, NHF, NHIS)? [yes, effective-dated]
24. Should schools already using AdhereHR be able to link it instead of the built-in HR? [later, via API]

## Super Admin
25. Who besides you will have platform roles at launch? [only you]
26. Support access: must every support login need the school's approval? [yes, always]

## Build process
27. Keep building in this cloud workspace with pushes to GitHub after each phase, and review via GitHub? [yes]
28. Are AWS account(s) already created (one for prod, one for backups)? [not yet; needed before Phase 9]
