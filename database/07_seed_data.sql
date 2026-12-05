-- ============================================================================
-- 07_seed_data.sql
-- Sample Catalogue Data (Categories, Authors, Books, Book Authors, Copies)
-- Note: No fake user or administrator credentials are inserted here.
-- Use scripts/create_admin.py to create administrator accounts securely.
-- ============================================================================
SET DEFINE OFF;

-- 1. CATEGORIES
MERGE INTO CATEGORIES t
USING (
    SELECT 'Software Engineering' AS CATEGORY_NAME, 'Software design, architecture, clean code, testing, and DevOps practices.' AS DESCRIPTION FROM DUAL UNION ALL
    SELECT 'Algorithms & Data Structures', 'Algorithm design, complexity analysis, and foundational data structures.' FROM DUAL UNION ALL
    SELECT 'Artificial Intelligence & ML', 'Machine learning, deep learning, NLP, and intelligent systems.' FROM DUAL UNION ALL
    SELECT 'Databases & Data Systems', 'Relational databases, SQL, distributed data systems, and big data.' FROM DUAL UNION ALL
    SELECT 'Programming Languages', 'Language design, idioms, and practical programming guides.' FROM DUAL UNION ALL
    SELECT 'Systems & Networking', 'Operating systems, computer networks, security, and infrastructure.' FROM DUAL UNION ALL
    SELECT 'Web & Mobile Development', 'Full-stack web frameworks, UI/UX, and mobile application development.' FROM DUAL UNION ALL
    SELECT 'Mathematics & Theory', 'Discrete mathematics, linear algebra, probability, and computation theory.' FROM DUAL
) s ON (t.CATEGORY_NAME = s.CATEGORY_NAME)
WHEN NOT MATCHED THEN
    INSERT (CATEGORY_NAME, DESCRIPTION) VALUES (s.CATEGORY_NAME, s.DESCRIPTION);

-- 2. AUTHORS
MERGE INTO AUTHORS t
USING (
    SELECT 'Robert C. Martin' AS AUTHOR_NAME, 'Software engineer and author of Clean Code and Clean Architecture.' AS BIOGRAPHY FROM DUAL UNION ALL
    SELECT 'Thomas H. Cormen', 'Professor of Computer Science and co-author of Introduction to Algorithms.' FROM DUAL UNION ALL
    SELECT 'Charles E. Leiserson', 'Professor of Computer Science and Engineering at MIT.' FROM DUAL UNION ALL
    SELECT 'Ronald L. Rivest', 'Cryptographer and Institute Professor at MIT.' FROM DUAL UNION ALL
    SELECT 'Eric Matthes', 'High school science and math teacher, author of Python Crash Course.' FROM DUAL UNION ALL
    SELECT 'Al Sweigart', 'Software developer and author of Automate the Boring Stuff with Python.' FROM DUAL UNION ALL
    SELECT 'Martin Fowler', 'Chief Scientist at ThoughtWorks and author on refactoring and architecture.' FROM DUAL UNION ALL
    SELECT 'Stuart Russell', 'Professor of Computer Science at UC Berkeley.' FROM DUAL UNION ALL
    SELECT 'Peter Norvig', 'Computer scientist and co-author of Artificial Intelligence: A Modern Approach.' FROM DUAL UNION ALL
    SELECT 'Ian Goodfellow', 'Research scientist known for generative adversarial networks and Deep Learning.' FROM DUAL UNION ALL
    SELECT 'Abraham Silberschatz', 'Professor of Computer Science at Yale University.' FROM DUAL UNION ALL
    SELECT 'Andrew S. Tanenbaum', 'Computer scientist and author of Modern Operating Systems and Computer Networks.' FROM DUAL UNION ALL
    SELECT 'Martin Kleppmann', 'Researcher in distributed systems and author of Designing Data-Intensive Applications.' FROM DUAL UNION ALL
    SELECT 'Luciano Ramalho', 'Technical principal and author of Fluent Python.' FROM DUAL UNION ALL
    SELECT 'Joshua Bloch', 'Software engineer and author of Effective Java.' FROM DUAL UNION ALL
    SELECT 'Brian W. Kernighan', 'Computer scientist and co-author of The C Programming Language.' FROM DUAL UNION ALL
    SELECT 'Dennis M. Ritchie', 'Creator of the C programming language and co-creator of Unix.' FROM DUAL UNION ALL
    SELECT 'Bjarne Stroustrup', 'Computer scientist and creator of the C++ programming language.' FROM DUAL UNION ALL
    SELECT 'Andrew Hunt', 'Software consultant and co-author of The Pragmatic Programmer.' FROM DUAL UNION ALL
    SELECT 'David Thomas', 'Programmer and co-author of The Pragmatic Programmer.' FROM DUAL UNION ALL
    SELECT 'Marijn Haverbeke', 'Programming language author and writer of Eloquent JavaScript.' FROM DUAL UNION ALL
    SELECT 'Aurelien Geron', 'Machine learning consultant and author of Hands-On Machine Learning.' FROM DUAL UNION ALL
    SELECT 'Donald E. Knuth', 'Professor Emeritus at Stanford University and author of TAOCP.' FROM DUAL UNION ALL
    SELECT 'Sam Newman', 'Independent consultant and author of Building Microservices.' FROM DUAL UNION ALL
    SELECT 'Gayle Laakmann McDowell', 'Software engineer and author of Cracking the Coding Interview.' FROM DUAL
) s ON (t.AUTHOR_NAME = s.AUTHOR_NAME)
WHEN NOT MATCHED THEN
    INSERT (AUTHOR_NAME, BIOGRAPHY) VALUES (s.AUTHOR_NAME, s.BIOGRAPHY);

-- 3. BOOKS (24 curated titles preserving core catalog from original application)
MERGE INTO BOOKS t
USING (
    SELECT '9780132350884' AS ISBN, 'Clean Code' AS TITLE, 'Software Engineering' AS CAT_NAME, 'Prentice Hall' AS PUBLISHER, 2008 AS PUB_YEAR, 'A handbook of agile software craftsmanship.' AS DESCRIPTION, 'SE-A1' AS SHELF FROM DUAL UNION ALL
    SELECT '9780134494166', 'Clean Architecture', 'Software Engineering', 'Prentice Hall', 2017, 'A craftsman''s guide to software structure and design.', 'SE-A2' FROM DUAL UNION ALL
    SELECT '9780135957059', 'The Pragmatic Programmer', 'Software Engineering', 'Addison-Wesley', 2019, 'Your journey to mastery in modern software engineering.', 'SE-A3' FROM DUAL UNION ALL
    SELECT '9780134757599', 'Refactoring', 'Software Engineering', 'Addison-Wesley', 2018, 'Improving the design of existing code.', 'SE-A4' FROM DUAL UNION ALL
    SELECT '9781492034025', 'Building Microservices', 'Software Engineering', 'O''Reilly Media', 2021, 'Designing fine-grained systems at scale.', 'SE-B1' FROM DUAL UNION ALL
    SELECT '9780262046305', 'Introduction to Algorithms', 'Algorithms & Data Structures', 'MIT Press', 2022, 'Comprehensive textbook on algorithms and data structures.', 'AL-A1' FROM DUAL UNION ALL
    SELECT '9780201896831', 'The Art of Computer Programming', 'Algorithms & Data Structures', 'Addison-Wesley', 1997, 'Fundamental algorithms and classical computer science.', 'AL-A2' FROM DUAL UNION ALL
    SELECT '9780984782857', 'Cracking the Coding Interview', 'Algorithms & Data Structures', 'CareerCup', 2015, '189 programming questions and solutions.', 'AL-B1' FROM DUAL UNION ALL
    SELECT '9780134610993', 'Artificial Intelligence: A Modern Approach', 'Artificial Intelligence & ML', 'Pearson', 2020, 'Foundational text covering search, logic, and machine learning.', 'AI-A1' FROM DUAL UNION ALL
    SELECT '9780262035613', 'Deep Learning', 'Artificial Intelligence & ML', 'MIT Press', 2016, 'Mathematical and conceptual foundations of deep neural networks.', 'AI-A2' FROM DUAL UNION ALL
    SELECT '9781098125974', 'Hands-On Machine Learning', 'Artificial Intelligence & ML', 'O''Reilly Media', 2022, 'Practical machine learning with Scikit-Learn, Keras, and TensorFlow.', 'AI-B1' FROM DUAL UNION ALL
    SELECT '9780078022159', 'Database System Concepts', 'Databases & Data Systems', 'McGraw-Hill', 2019, 'Core concepts of relational database design, SQL, and transactions.', 'DB-A1' FROM DUAL UNION ALL
    SELECT '9781449373320', 'Designing Data-Intensive Applications', 'Databases & Data Systems', 'O''Reilly Media', 2017, 'The big ideas behind reliable, scalable, and maintainable systems.', 'DB-A2' FROM DUAL UNION ALL
    SELECT '9781718502703', 'Python Crash Course', 'Programming Languages', 'No Starch Press', 2023, 'A hands-on, project-based introduction to programming in Python.', 'PL-A1' FROM DUAL UNION ALL
    SELECT '9781593279929', 'Automate the Boring Stuff', 'Programming Languages', 'No Starch Press', 2019, 'Practical programming for total beginners using Python.', 'PL-A2' FROM DUAL UNION ALL
    SELECT '9781492056355', 'Fluent Python', 'Programming Languages', 'O''Reilly Media', 2022, 'Clear, concise, and effective Python programming.', 'PL-A3' FROM DUAL UNION ALL
    SELECT '9780134685991', 'Effective Java', 'Programming Languages', 'Addison-Wesley', 2018, 'Best practices for the Java platform.', 'PL-B1' FROM DUAL UNION ALL
    SELECT '9780131103627', 'C Programming Language', 'Programming Languages', 'Prentice Hall', 1988, 'The definitive guide to ANSI C.', 'PL-B2' FROM DUAL UNION ALL
    SELECT '9780321563842', 'The C++ Programming Language', 'Programming Languages', 'Addison-Wesley', 2013, 'Comprehensive reference to C++11 and core language design.', 'PL-B3' FROM DUAL UNION ALL
    SELECT '9781593279509', 'Eloquent JavaScript', 'Web & Mobile Development', 'No Starch Press', 2018, 'A modern introduction to programming and the web.', 'WB-A1' FROM DUAL UNION ALL
    SELECT '9780133591620', 'Modern Operating Systems', 'Systems & Networking', 'Pearson', 2014, 'Principles and architecture of modern operating systems.', 'SY-A1' FROM DUAL UNION ALL
    SELECT '9780132126953', 'Computer Networks', 'Systems & Networking', 'Pearson', 2010, 'Comprehensive coverage of network protocols and architecture.', 'SY-A2' FROM DUAL UNION ALL
    SELECT '9781119800361', 'Operating System Concepts', 'Systems & Networking', 'Wiley', 2018, 'Classic textbook on OS design, concurrency, and memory management.', 'SY-B1' FROM DUAL UNION ALL
    SELECT '9780073383095', 'Discrete Mathematics', 'Mathematics & Theory', 'McGraw-Hill', 2018, 'Logic, proofs, sets, combinatorics, and graph theory for CS.', 'MT-A1' FROM DUAL
) s ON (t.ISBN = s.ISBN)
WHEN NOT MATCHED THEN
    INSERT (ISBN, TITLE, CATEGORY_ID, PUBLISHER, PUBLICATION_YEAR, DESCRIPTION, SHELF_LOCATION)
    VALUES (
        s.ISBN,
        s.TITLE,
        (SELECT CATEGORY_ID FROM CATEGORIES WHERE CATEGORY_NAME = s.CAT_NAME),
        s.PUBLISHER,
        s.PUB_YEAR,
        s.DESCRIPTION,
        s.SHELF
    );

-- 4. BOOK_AUTHORS (Including multi-author books)
MERGE INTO BOOK_AUTHORS t
USING (
    SELECT '9780132350884' AS ISBN, 'Robert C. Martin' AS AUTHOR_NAME FROM DUAL UNION ALL
    SELECT '9780134494166', 'Robert C. Martin' FROM DUAL UNION ALL
    SELECT '9780135957059', 'Andrew Hunt' FROM DUAL UNION ALL
    SELECT '9780135957059', 'David Thomas' FROM DUAL UNION ALL
    SELECT '9780134757599', 'Martin Fowler' FROM DUAL UNION ALL
    SELECT '9781492034025', 'Sam Newman' FROM DUAL UNION ALL
    SELECT '9780262046305', 'Thomas H. Cormen' FROM DUAL UNION ALL
    SELECT '9780262046305', 'Charles E. Leiserson' FROM DUAL UNION ALL
    SELECT '9780262046305', 'Ronald L. Rivest' FROM DUAL UNION ALL
    SELECT '9780201896831', 'Donald E. Knuth' FROM DUAL UNION ALL
    SELECT '9780984782857', 'Gayle Laakmann McDowell' FROM DUAL UNION ALL
    SELECT '9780134610993', 'Stuart Russell' FROM DUAL UNION ALL
    SELECT '9780134610993', 'Peter Norvig' FROM DUAL UNION ALL
    SELECT '9780262035613', 'Ian Goodfellow' FROM DUAL UNION ALL
    SELECT '9781098125974', 'Aurelien Geron' FROM DUAL UNION ALL
    SELECT '9780078022159', 'Abraham Silberschatz' FROM DUAL UNION ALL
    SELECT '9781449373320', 'Martin Kleppmann' FROM DUAL UNION ALL
    SELECT '9781718502703', 'Eric Matthes' FROM DUAL UNION ALL
    SELECT '9781593279929', 'Al Sweigart' FROM DUAL UNION ALL
    SELECT '9781492056355', 'Luciano Ramalho' FROM DUAL UNION ALL
    SELECT '9780134685991', 'Joshua Bloch' FROM DUAL UNION ALL
    SELECT '9780131103627', 'Brian W. Kernighan' FROM DUAL UNION ALL
    SELECT '9780131103627', 'Dennis M. Ritchie' FROM DUAL UNION ALL
    SELECT '9780321563842', 'Bjarne Stroustrup' FROM DUAL UNION ALL
    SELECT '9781593279509', 'Marijn Haverbeke' FROM DUAL UNION ALL
    SELECT '9780133591620', 'Andrew S. Tanenbaum' FROM DUAL UNION ALL
    SELECT '9780132126953', 'Andrew S. Tanenbaum' FROM DUAL UNION ALL
    SELECT '9781119800361', 'Abraham Silberschatz' FROM DUAL UNION ALL
    SELECT '9780073383095', 'Thomas H. Cormen' FROM DUAL
) s
ON (
    t.BOOK_ID = (SELECT BOOK_ID FROM BOOKS WHERE ISBN = s.ISBN)
    AND t.AUTHOR_ID = (SELECT AUTHOR_ID FROM AUTHORS WHERE AUTHOR_NAME = s.AUTHOR_NAME)
)
WHEN NOT MATCHED THEN
    INSERT (BOOK_ID, AUTHOR_ID)
    VALUES (
        (SELECT BOOK_ID FROM BOOKS WHERE ISBN = s.ISBN),
        (SELECT AUTHOR_ID FROM AUTHORS WHERE AUTHOR_NAME = s.AUTHOR_NAME)
    );

-- 5. BOOK_COPIES (Multiple physical copies per book with unique accession numbers)
MERGE INTO BOOK_COPIES t
USING (
    SELECT '9780132350884' AS ISBN, 'ACC-1001-A' AS ACC, 'Available' AS STATUS, 'Good' AS COND FROM DUAL UNION ALL
    SELECT '9780132350884', 'ACC-1001-B', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9780132350884', 'ACC-1001-C', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780134494166', 'ACC-1002-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780134494166', 'ACC-1002-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780135957059', 'ACC-1003-A', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9780135957059', 'ACC-1003-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780134757599', 'ACC-1004-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781492034025', 'ACC-1005-A', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9780262046305', 'ACC-1006-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780262046305', 'ACC-1006-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780262046305', 'ACC-1006-C', 'Available', 'Fair' FROM DUAL UNION ALL
    SELECT '9780201896831', 'ACC-1007-A', 'Damaged', 'Damaged' FROM DUAL UNION ALL
    SELECT '9780984782857', 'ACC-1008-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780984782857', 'ACC-1008-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780134610993', 'ACC-1009-A', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9780134610993', 'ACC-1009-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780262035613', 'ACC-1010-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781098125974', 'ACC-1011-A', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9781098125974', 'ACC-1011-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780078022159', 'ACC-1012-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780078022159', 'ACC-1012-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781449373320', 'ACC-1013-A', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9781449373320', 'ACC-1013-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781718502703', 'ACC-1014-A', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9781718502703', 'ACC-1014-B', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781593279929', 'ACC-1015-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781492056355', 'ACC-1016-A', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9780134685991', 'ACC-1017-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780131103627', 'ACC-1018-A', 'Available', 'Fair' FROM DUAL UNION ALL
    SELECT '9780321563842', 'ACC-1019-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781593279509', 'ACC-1020-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781593279509', 'ACC-1020-B', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9780133591620', 'ACC-1021-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9780132126953', 'ACC-1022-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781119800361', 'ACC-1023-A', 'Available', 'Good' FROM DUAL UNION ALL
    SELECT '9781119800361', 'ACC-1023-B', 'Available', 'New' FROM DUAL UNION ALL
    SELECT '9780073383095', 'ACC-1024-A', 'Available', 'Good' FROM DUAL
) s ON (t.ACCESSION_NUMBER = s.ACC)
WHEN NOT MATCHED THEN
    INSERT (BOOK_ID, ACCESSION_NUMBER, COPY_STATUS, CONDITION_STATUS)
    VALUES (
        (SELECT BOOK_ID FROM BOOKS WHERE ISBN = s.ISBN),
        s.ACC,
        s.STATUS,
        s.COND
    );

COMMIT;
