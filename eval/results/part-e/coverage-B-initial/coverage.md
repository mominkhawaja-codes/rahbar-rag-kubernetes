# Query coverage: coverage-b-20261129T120253Z

- Golden questions used: 38 (index B), queries: 40
- Model `nomic-embed-text` (digest 0a109f422b47), query prefix on both sides, cosine similarity
- Covered = best similarity >= **0.7**; borderline [0.6, 0.7) is reported but not counted as covered
- **Coverage 70.0%** (28 of 40); target 85%: **NOT MET**
- Borderline 9, uncovered 3; queries whose measured status differs from the intended one: L02, L13, L23, L33, L34, L35

| Query | Intended | Best | Status | Nearest golden question (top 3) |
| --- | --- | --- | --- | --- |
| L01 whats the lowest cgpa i can have before they put me on warning | covered | 0.799 | covered | q01 0.799; q14 0.712; q15 0.655 |
| L02 Can a HOD excuse missed classes? what's the limit? | covered | 0.684 | borderline | q03 0.684; q05 0.653; q19 0.646 |
| L03 how many years max do I get to finish my BS? | covered | 0.790 | covered | q04 0.790; h05 0.664; s01 0.658 |
| L04 last date to drop a subject this semester | covered | 0.785 | covered | q05 0.785; q07 0.662; s02 0.655 |
| L05 if I leave a course midway, is my tuition returned? | covered | 0.799 | covered | q06 0.799; s05 0.747; q05 0.693 |
| L06 How many semesters can I put my studies on hold? | covered | 0.824 | covered | q07 0.824; q05 0.770; s01 0.680 |
| L07 which sgpa is needed for dean's honours list | covered | 0.900 | covered | q08 0.900; q09 0.710; h08 0.566 |
| L08 Is the summer term shorter than a normal semester, and who can take it? | covered | 0.852 | covered | q10 0.852; q05 0.678; q07 0.670 |
| L09 What grade point does a B+ carry on my transcript? | covered | 0.830 | covered | q16 0.830; q01 0.627; q09 0.622 |
| L10 If I got an F, which grade is used in my CGPA after I retake the course? | covered | 0.803 | covered | s11 0.803; q15 0.722; q01 0.653 |
| L11 How much do I pay per credit hour as a BS student this year? | covered | 0.861 | covered | q11 0.861; h04 0.650; q13 0.648 |
| L12 Do I get the security deposit back when I leave? | covered | 0.756 | covered | q12 0.756; s05 0.730; q06 0.696 |
| L13 How much is the one-time admission fee? | covered | 0.696 | borderline | q13 0.696; s03 0.664; h07 0.642 |
| L14 price of getting an official transcript copy | covered | 0.934 | covered | h01 0.934; s08 0.615; h07 0.557 |
| L15 What is the charge for moving from one campus to another? | covered | 0.850 | covered | h07 0.850; s12 0.720; s03 0.709 |
| L16 How much is a shared room in the hostel for a semester? | covered | 0.870 | covered | s03 0.870; s05 0.733; s14 0.725 |
| L17 What is the rent of a one-person hostel room? | covered | 0.866 | covered | h02 0.866; s03 0.740; s04 0.655 |
| L18 when must hostel students be inside on weekends? | covered | 0.825 | covered | s04 0.825; s03 0.688; s05 0.658 |
| L19 Will I be refunded if I move out of the hostel before the semester ends? | covered | 0.886 | covered | s05 0.886; q06 0.696; s04 0.671 |
| L20 How many library books can a BS student take home at once? | covered | 0.835 | covered | s01 0.835; h04 0.747; s02 0.697 |
| L21 How much is charged for each day a library book is late? | covered | 0.732 | covered | s02 0.732; s01 0.637; s08 0.617 |
| L22 At what unpaid fine amount does the library stop lending to me? | covered | 0.798 | covered | s02 0.798; h04 0.675; s01 0.664 |
| L23 How many days do I have to challenge my exam marks? | covered | 0.691 | borderline | h03 0.691; h05 0.626; q04 0.620 |
| L24 If rechecking raises my marks do I get the appeal fee back? | covered | 0.887 | covered | s07 0.887; q06 0.674; h03 0.618 |
| L25 How long can a start-up use the university's research IP without paying? | covered | 0.845 | covered | s09 0.845; h08 0.688; s13 0.676 |
| L26 Where do I send my start-up proposal as a faculty member? | covered | 0.870 | covered | h08 0.870; s09 0.693; h05 0.644 |
| L27 I lost my university ID card, what do I pay for a new one? | covered | 0.833 | covered | s08 0.833; s05 0.651; s13 0.627 |
| L28 What does the letter W mean on my result? | covered | 0.791 | covered | h06 0.791; s07 0.510; q19 0.506 |
| L29 How long does it take to get a bonafide certificate and what does it cost? | uncovered | 0.600 | uncovered | q04 0.600; h05 0.583; h01 0.577 |
| L30 When is the counselling centre open, and do I need an appointment? | uncovered | 0.600 | borderline | s13 0.600; s04 0.591; h05 0.566 |
| L31 Who is eligible to be allotted a hostel room? | uncovered | 0.692 | borderline | s04 0.692; s03 0.639; h05 0.613 |
| L32 How do I get a library card and who can become a member? | uncovered | 0.635 | borderline | s02 0.635; s01 0.612; s08 0.592 |
| L33 Who is allowed to submit an examination appeal, and who decides it? | uncovered | 0.748 | covered | h03 0.748; s07 0.715; q19 0.613 |
| L34 What reports must a faculty start-up submit, and how often? | uncovered | 0.810 | covered | h08 0.810; s09 0.727; h05 0.677 |
| L35 Can a student get financial assistance or a fee loan from the university? | uncovered | 0.704 | covered | s13 0.704; q13 0.680; h04 0.657 |
| L36 What are the rules on using mobile phones in the examination hall? | uncovered | 0.640 | borderline | q19 0.640; q09 0.592; q02 0.585 |
| L37 What time does the last campus shuttle leave for the city bus terminal? | uncovered | 0.580 | uncovered | s13 0.580; s12 0.571; s05 0.561 |
| L38 What are the cafeteria opening hours? | uncovered | 0.590 | uncovered | h05 0.590; s04 0.559; h03 0.539 |
| L39 What documents does an international student need to get a visa? | uncovered | 0.647 | borderline | q09 0.647; q19 0.624; s13 0.620 |
| L40 Can I keep a pet in my hostel room? | uncovered | 0.649 | borderline | s04 0.649; s05 0.646; s03 0.609 |

## Not covered, by declared topic

- **absence condonation**: L02
- **admission fee**: L13
- **appeal time limit**: L23
- **bonafide certificate**: L29
- **cafeteria**: L38
- **campus shuttle**: L37
- **counselling centre**: L30
- **examination hall conduct**: L36
- **hostel eligibility and allotment**: L31
- **hostel pets**: L40
- **international student visa**: L39
- **library membership**: L32
