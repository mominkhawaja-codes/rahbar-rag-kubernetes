# Live-query candidates for review

Origin of every row: drafted by an AI assistant as a candidate, **not observed user traffic**. Edit, replace or approve each one; record the decision in `eval/queries/live-queries.jsonl` (`review.status` approved / edited / rejected, with your name and the date).

| id | Query | Intended | Area | Declared topic | Basis | Based on / supported by | Decision (approve / edit / replace) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| L01 | whats the lowest cgpa i can have before they put me on warning | covered | academic | academic warning CGPA | covered-by-golden | q01 | |
| L02 | Can a HOD excuse missed classes? what's the limit? | covered | academic | absence condonation | covered-by-golden | q03 | |
| L03 | how many years max do I get to finish my BS? | covered | academic | degree duration | covered-by-golden | q04 | |
| L04 | last date to drop a subject this semester | covered | academic | add/drop deadline | covered-by-golden | q05 | |
| L05 | if I leave a course midway, is my tuition returned? | covered | academic | withdrawal refund | covered-by-golden | q06 | |
| L06 | How many semesters can I put my studies on hold? | covered | academic | admission freeze | covered-by-golden | q07 | |
| L07 | which sgpa is needed for dean's honours list | covered | academic | Dean's list | covered-by-golden | q08 | |
| L08 | Is the summer term shorter than a normal semester, and who can take it? | covered | academic | summer semester | covered-by-golden | q10 | |
| L09 | What grade point does a B+ carry on my transcript? | covered | academic | grade points | covered-by-golden | q16 | |
| L10 | If I got an F, which grade is used in my CGPA after I retake the course? | covered | academic | course repetition | covered-by-golden | s11 | |
| L11 | How much do I pay per credit hour as a BS student this year? | covered | fees | tuition fee | covered-by-golden | q11 | |
| L12 | Do I get the security deposit back when I leave? | covered | fees | security deposit | covered-by-golden | q12 | |
| L13 | How much is the one-time admission fee? | covered | fees | admission fee | covered-by-golden | q13 | |
| L14 | price of getting an official transcript copy | covered | fees | transcript fee | covered-by-golden | h01 | |
| L15 | What is the charge for moving from one campus to another? | covered | fees | campus transfer fee | covered-by-golden | h07 | |
| L16 | How much is a shared room in the hostel for a semester? | covered | hostel | hostel room fee | covered-by-golden | s03 | |
| L17 | What is the rent of a one-person hostel room? | covered | hostel | hostel room fee | covered-by-golden | h02 | |
| L18 | when must hostel students be inside on weekends? | covered | hostel | hostel curfew | covered-by-golden | s04 | |
| L19 | Will I be refunded if I move out of the hostel before the semester ends? | covered | hostel | leaving the hostel | covered-by-golden | s05 | |
| L20 | How many library books can a BS student take home at once? | covered | library | borrowing limit | covered-by-golden | s01,h04 | |
| L21 | How much is charged for each day a library book is late? | covered | library | library fine | covered-by-golden | s02 | |
| L22 | At what unpaid fine amount does the library stop lending to me? | covered | library | borrowing suspension | covered-by-golden | s02 | |
| L23 | How many days do I have to challenge my exam marks? | covered | appeals | appeal time limit | covered-by-golden | h03 | |
| L24 | If rechecking raises my marks do I get the appeal fee back? | covered | appeals | appeal fee refund | covered-by-golden | s07 | |
| L25 | How long can a start-up use the university's research IP without paying? | covered | faculty-policy | start-up IP licence | covered-by-golden | s09 | |
| L26 | Where do I send my start-up proposal as a faculty member? | covered | faculty-policy | start-up application | covered-by-golden | h08 | |
| L27 | I lost my university ID card, what do I pay for a new one? | covered | student-affairs | replacement card | covered-by-golden | s08 | |
| L28 | What does the letter W mean on my result? | covered | academic | grade W | covered-by-golden | h06 | |
| L29 | How long does it take to get a bonafide certificate and what does it cost? | uncovered | student-affairs | bonafide certificate | in-corpus-not-in-golden | student-affairs-faq-2026.md 2.1 (top-1 retrieval 0.857) | |
| L30 | When is the counselling centre open, and do I need an appointment? | uncovered | student-affairs | counselling centre | in-corpus-not-in-golden | student-affairs-faq-2026.md 3.1-3.2 (0.811) | |
| L31 | Who is eligible to be allotted a hostel room? | uncovered | hostel | hostel eligibility and allotment | in-corpus-not-in-golden | hostel-residence-policy-2026.html 1.1-1.2 (0.765); note: golden q17 (how to apply for a hostel room) is A-only, so it is excluded when scoring index B but would match this query when scoring index A, which affects the Batch A coverage comparison | |
| L32 | How do I get a library card and who can become a member? | uncovered | library | library membership | in-corpus-not-in-golden | library-borrowing-rules-2026.pdf 1.1-1.3 (0.794) | |
| L33 | Who is allowed to submit an examination appeal, and who decides it? | uncovered | appeals | who may appeal and who decides | in-corpus-not-in-golden | examination-appeals-procedure-2026.md 1.1-1.3, 5.x (0.807) | |
| L34 | What reports must a faculty start-up submit, and how often? | uncovered | faculty-policy | start-up reporting duties | in-corpus-not-in-golden | faculty-entrepreneurship-policy-2026-revision.pdf 5.1-5.2 (0.849) | |
| L35 | Can a student get financial assistance or a fee loan from the university? | uncovered | fees | financial assistance and study loan | in-corpus-not-in-golden | student-handbook-jun-2026.pdf II Financial Rules; annual-report-2019-20.pdf Study Loan (0.829) | |
| L36 | What are the rules on using mobile phones in the examination hall? | uncovered | academic | examination hall conduct | in-corpus-not-in-golden | student-handbook-jun-2026.pdf V Examination Rules (0.873) | |
| L37 | What time does the last campus shuttle leave for the city bus terminal? | uncovered | transport | campus shuttle | outside-corpus | the shuttle notice exists in Batch B but was quarantined and is not in the index; no indexed passage answers it (top-1 0.601) | |
| L38 | What are the cafeteria opening hours? | uncovered | student-affairs | cafeteria | outside-corpus | the word cafeteria appears in annual-report campus descriptions (5 chunks), but cafeteria opening hours were not verified in any indexed passage; top-1 retrieval 0.619 was off-topic | |
| L39 | What documents does an international student need to get a visa? | uncovered | admissions | international student visa | outside-corpus | no indexed passage answers it (top-1 0.698, application documents only) | |
| L40 | Can I keep a pet in my hostel room? | uncovered | hostel | hostel pets | outside-corpus | the hostel policy has no clause on pets or animals (source searched for pet and animal; its conduct clauses 4.1-4.3 cover appliances and cleanliness; top-1 0.710) | |
