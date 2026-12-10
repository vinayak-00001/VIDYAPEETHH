import type {
  ExtractedQuestion,
  QuestionPaper,
  Subject,
  SyllabusModule,
} from "@/types/academic";

export const MAKAUT_BRANCHES = [
  "CSE",
  "AIML",
  "IT",
  "ECE",
  "IOT",
  "CS",
  "CSBS",
  "DS",
  "EE",
  "ME",
  "CE",
] as const;

export const SUBJECTS: Subject[] = [
  {
    code: "PEC-AI601",
    name: "Machine Learning",
    offerings: [
      { branch: "AIML", semester: 5, offeringCode: "PEC-AI502" },
      { branch: "CSE", semester: 7, offeringCode: "PCC-CS701" },
      { branch: "IT", semester: 6, offeringCode: "PEC-IT602" },
    ],
    storedPapersCount: 14,
  },
  {
    code: "PCC-CS501",
    name: "Database Management Systems",
    offerings: [
      { branch: "CSE", semester: 5 },
      { branch: "IT", semester: 5 },
    ],
    storedPapersCount: 18,
  },
  {
    code: "PCC-CS401",
    name: "Operating Systems",
    offerings: [
      { branch: "CSE", semester: 4 },
      { branch: "IT", semester: 4 },
      { branch: "AIML", semester: 4 },
    ],
    storedPapersCount: 16,
  },
  {
    code: "PCC-CS601",
    name: "Compiler Design",
    offerings: [
      { branch: "CSE", semester: 6 },
      { branch: "IT", semester: 6 },
    ],
    storedPapersCount: 12,
  },
  {
    code: "PCC-CS701",
    name: "Computer Networks",
    offerings: [
      { branch: "CSE", semester: 7 },
      { branch: "ECE", semester: 6 },
    ],
    storedPapersCount: 15,
  },
  {
    code: "PCC-CS301",
    name: "Data Structures & Algorithms",
    offerings: [
      { branch: "CSE", semester: 3 },
      { branch: "IT", semester: 3 },
      { branch: "AIML", semester: 3 },
    ],
    storedPapersCount: 21,
  },
];

export const SYLLABUS_MODULES: SyllabusModule[] = [
  // Machine Learning (PEC-AI601)
  {
    id: "ml-mod-1",
    subjectCode: "PEC-AI601",
    order: 1,
    title: "Module 1: Supervised Learning",
  },
  {
    id: "ml-mod-2",
    subjectCode: "PEC-AI601",
    order: 2,
    title: "Module 2: Decision Trees & Ensemble Methods",
  },
  {
    id: "ml-mod-3",
    subjectCode: "PEC-AI601",
    order: 3,
    title: "Module 3: Neural Networks & Backpropagation",
  },
  {
    id: "ml-mod-4",
    subjectCode: "PEC-AI601",
    order: 4,
    title: "Module 4: Unsupervised Learning & Clustering",
  },

  // DBMS (PCC-CS501)
  {
    id: "dbms-mod-1",
    subjectCode: "PCC-CS501",
    order: 1,
    title: "Module 1: ER Model & Relational Algebra",
  },
  {
    id: "dbms-mod-2",
    subjectCode: "PCC-CS501",
    order: 2,
    title: "Module 2: Normalization & Functional Dependencies",
  },
  {
    id: "dbms-mod-3",
    subjectCode: "PCC-CS501",
    order: 3,
    title: "Module 3: Transactions, Concurrency & Recovery",
  },

  // Operating Systems (PCC-CS401)
  {
    id: "os-mod-1",
    subjectCode: "PCC-CS401",
    order: 1,
    title: "Module 1: Process Management & CPU Scheduling",
  },
  {
    id: "os-mod-2",
    subjectCode: "PCC-CS401",
    order: 2,
    title: "Module 2: Deadlocks & Synchronization",
  },
  {
    id: "os-mod-3",
    subjectCode: "PCC-CS401",
    order: 3,
    title: "Module 3: Memory Management & Virtual Memory",
  },

  // Compiler Design (PCC-CS601)
  {
    id: "cd-mod-1",
    subjectCode: "PCC-CS601",
    order: 1,
    title: "Module 1: Lexical Analysis & Finite Automata",
  },
  {
    id: "cd-mod-2",
    subjectCode: "PCC-CS601",
    order: 2,
    title: "Module 2: Syntax Analysis (LL & LR Parsers)",
  },

  // Computer Networks (PCC-CS701)
  {
    id: "cn-mod-1",
    subjectCode: "PCC-CS701",
    order: 1,
    title: "Module 1: OSI Model & Data Link Layer",
  },
  {
    id: "cn-mod-2",
    subjectCode: "PCC-CS701",
    order: 2,
    title: "Module 2: Network Layer & Routing Protocols",
  },
  {
    id: "cn-mod-3",
    subjectCode: "PCC-CS701",
    order: 3,
    title: "Module 3: Transport Layer (TCP/UDP) & Congestion",
  },

  // DSA (PCC-CS301)
  {
    id: "dsa-mod-1",
    subjectCode: "PCC-CS301",
    order: 1,
    title: "Module 1: Asymptotic Analysis & Linked Lists",
  },
  {
    id: "dsa-mod-2",
    subjectCode: "PCC-CS301",
    order: 2,
    title: "Module 2: Trees, Heaps & Graphs",
  },
];

export const QUESTION_PAPERS: QuestionPaper[] = [
  {
    id: "pcc-cs701-cse-2023-end",
    subjectCode: "PCC-CS701",
    subjectName: "Machine Learning",
    relatedSubjectCode: "PEC-AI601",
    branch: "CSE",
    semester: 7,
    examType: "End Sem",
    year: 2023,
    session: "Odd 2023",
    timeAllotted: "3 Hours",
    fullMarks: 70,
    pdfFileName: "PCC-CS701_Machine_Learning_CSE_Sem7_2023_EndSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PCC-CS701",
          subjectTitle: "MACHINE LEARNING",
          timeAllotted: "3 Hours",
          fullMarks: 70,
          generalInstruction:
            "The figures in the margin indicate full marks. Candidates are required to give their answers in their own words as far as practicable.",
        },
        sections: [
          {
            title: "Group — A (Very Short Answer Type Questions)",
            instruction: "1. Answer any ten of the following: [1 × 10 = 10]",
            items: [
              {
                numberLabel: "(i)",
                text: "What is the difference between supervised and unsupervised learning?",
              },
              {
                numberLabel: "(ii)",
                text: "Define overfitting in the context of machine learning models.",
              },
              {
                numberLabel: "(iii)",
                text: "What is the purpose of an activation function in a neural network?",
              },
              {
                numberLabel: "(iv)",
                text: "State the formula for Gini Impurity used in Decision Trees.",
              },
              {
                numberLabel: "(v)",
                text: "What is a confusion matrix?",
              },
            ],
          },
          {
            title: "Group — B (Short Answer Type Questions)",
            instruction: "Answer any three of the following: [5 × 3 = 15]",
            items: [
              {
                numberLabel: "2. (a)",
                text: "Explain the bias-variance trade-off with a neat diagram.",
                marks: 5,
              },
              {
                numberLabel: "2. (b)",
                text: "Derive the gradient descent update rule for linear regression.",
                marks: 5,
              },
              {
                numberLabel: "3.",
                text: "Explain how Information Gain and Entropy are used to select the root node in ID3 Decision Tree algorithm.",
                marks: 5,
              },
            ],
          },
        ],
      },
      {
        pageNumber: 2,
        headerNote: "PCC-CS701 / Machine Learning",
        sections: [
          {
            title: "Group — C (Long Answer Type Questions)",
            instruction: "Answer any three of the following: [15 × 3 = 45]",
            items: [
              {
                numberLabel: "4. (a)",
                text: "Explain the working principle of Support Vector Machines (SVM). What is the role of kernel trick?",
                marks: 8,
              },
              {
                numberLabel: "4. (b)",
                text: "Differentiate between hard margin and soft margin SVM.",
                marks: 7,
              },
              {
                numberLabel: "5. (a)",
                text: "Describe the K-Means clustering algorithm step by step.",
                marks: 8,
              },
              {
                numberLabel: "5. (b)",
                text: "How do you determine the optimal value of K using the Elbow Method?",
                marks: 7,
              },
            ],
          },
        ],
      },
      {
        pageNumber: 3,
        headerNote: "PCC-CS701 / Machine Learning",
        sections: [
          {
            title: "Group — C (Continued)",
            items: [
              {
                numberLabel: "6. (a)",
                text: "Explain the Backpropagation algorithm in a Multi-Layer Perceptron (MLP).",
                marks: 10,
              },
              {
                numberLabel: "6. (b)",
                text: "Write a short note on Principal Component Analysis (PCA) for dimensionality reduction.",
                marks: 5,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
  {
    id: "pec-ai502-aiml-2022-end",
    subjectCode: "PEC-AI502",
    subjectName: "Machine Learning",
    relatedSubjectCode: "PEC-AI601",
    branch: "AIML",
    semester: 5,
    examType: "End Sem",
    year: 2022,
    session: "Odd 2022",
    timeAllotted: "3 Hours",
    fullMarks: 70,
    pdfFileName: "PEC-AI502_Machine_Learning_AIML_Sem5_2022_EndSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PEC-AI502",
          subjectTitle: "MACHINE LEARNING",
          timeAllotted: "3 Hours",
          fullMarks: 70,
          generalInstruction:
            "The figures in the margin indicate full marks. Candidates are required to give their answers in their own words as far as practicable.",
        },
        sections: [
          {
            title: "Group — B & Group — C Selected Questions",
            items: [
              {
                numberLabel: "2. (b)",
                text: "Derive the normal equation for Ordinary Least Squares (OLS) linear regression. Compare the computational complexity of solving OLS via the normal equation versus Gradient Descent for large feature spaces.",
                marks: 10,
              },
              {
                numberLabel: "4. (a)",
                text: "Explain Random Forest bagging and out-of-bag error estimation with an illustrative example.",
                marks: 5,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
  {
    id: "pec-it602-it-2023-end",
    subjectCode: "PEC-IT602",
    subjectName: "Machine Learning",
    relatedSubjectCode: "PEC-AI601",
    branch: "IT",
    semester: 6,
    examType: "End Sem",
    year: 2023,
    session: "Even 2023",
    timeAllotted: "3 Hours",
    fullMarks: 70,
    pdfFileName: "PEC-IT602_Machine_Learning_IT_Sem6_2023_EndSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PEC-IT602",
          subjectTitle: "MACHINE LEARNING",
          timeAllotted: "3 Hours",
          fullMarks: 70,
          generalInstruction:
            "The figures in the margin indicate full marks. Candidates are required to give their answers in their own words as far as practicable.",
        },
        sections: [
          {
            title: "Group — B (Short Answer Type Questions)",
            items: [
              {
                numberLabel: "5. (a)",
                text: "Why is Logistic Regression preferred over Linear Regression for binary classification problems? Write down the sigmoid activation function and the binary cross-entropy loss function.",
                marks: 5,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
  {
    id: "pcc-cs501-cse-2023-end",
    subjectCode: "PCC-CS501",
    subjectName: "Database Management Systems",
    relatedSubjectCode: "PCC-CS501",
    branch: "CSE",
    semester: 5,
    examType: "End Sem",
    year: 2023,
    session: "Odd 2023",
    timeAllotted: "3 Hours",
    fullMarks: 70,
    pdfFileName: "PCC-CS501_DBMS_CSE_Sem5_2023_EndSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PCC-CS501",
          subjectTitle: "DATABASE MANAGEMENT SYSTEMS",
          timeAllotted: "3 Hours",
          fullMarks: 70,
          generalInstruction:
            "The figures in the margin indicate full marks. Candidates are required to give their answers in their own words as far as practicable.",
        },
        sections: [
          {
            title: "Group — B & Group — C",
            items: [
              {
                numberLabel: "2. (a)",
                text: "Define Boyce-Codd Normal Form (BCNF). How is BCNF stricter than 3NF? Illustrate with a relational schema example.",
                marks: 5,
              },
              {
                numberLabel: "4. (a)",
                text: "Explain ACID properties of a transaction and describe conflict serializability using a precedence graph.",
                marks: 10,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
  {
    id: "pcc-cs401-cse-2023-end",
    subjectCode: "PCC-CS401",
    subjectName: "Operating Systems",
    relatedSubjectCode: "PCC-CS401",
    branch: "CSE",
    semester: 4,
    examType: "End Sem",
    year: 2023,
    session: "Even 2023",
    timeAllotted: "3 Hours",
    fullMarks: 70,
    pdfFileName: "PCC-CS401_Operating_Systems_CSE_Sem4_2023_EndSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PCC-CS401",
          subjectTitle: "OPERATING SYSTEMS",
          timeAllotted: "3 Hours",
          fullMarks: 70,
          generalInstruction:
            "The figures in the margin indicate full marks. Candidates are required to give their answers in their own words as far as practicable.",
        },
        sections: [
          {
            title: "Group — B & Group — C",
            items: [
              {
                numberLabel: "3. (a)",
                text: "State the four necessary conditions for a deadlock to occur. Explain how Banker's algorithm avoids deadlock.",
                marks: 8,
              },
              {
                numberLabel: "5. (b)",
                text: "Explain Belady's anomaly in page replacement algorithms with a reference string example for FIFO.",
                marks: 5,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
  {
    id: "pcc-cs601-it-2023-end",
    subjectCode: "PCC-CS601",
    subjectName: "Compiler Design",
    relatedSubjectCode: "PCC-CS601",
    branch: "IT",
    semester: 6,
    examType: "End Sem",
    year: 2023,
    session: "Even 2023",
    timeAllotted: "3 Hours",
    fullMarks: 70,
    pdfFileName: "PCC-CS601_Compiler_Design_IT_Sem6_2023_EndSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PCC-CS601",
          subjectTitle: "COMPILER DESIGN",
          timeAllotted: "3 Hours",
          fullMarks: 70,
          generalInstruction:
            "The figures in the margin indicate full marks. Candidates are required to give their answers in their own words as far as practicable.",
        },
        sections: [
          {
            title: "Group — B",
            items: [
              {
                numberLabel: "2. (a)",
                text: "Differentiate between LL(1) and LALR(1) parsers. Explain left recursion elimination with an example grammar.",
                marks: 5,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
  {
    id: "pcc-cs701-cn-ece-2023-end",
    subjectCode: "PCC-CS701",
    subjectName: "Computer Networks",
    relatedSubjectCode: "PCC-CS701",
    branch: "ECE",
    semester: 6,
    examType: "End Sem",
    year: 2023,
    session: "Even 2023",
    timeAllotted: "3 Hours",
    fullMarks: 70,
    pdfFileName: "PCC-CS701_Computer_Networks_ECE_Sem6_2023_EndSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PCC-CS701",
          subjectTitle: "COMPUTER NETWORKS",
          timeAllotted: "3 Hours",
          fullMarks: 70,
          generalInstruction:
            "The figures in the margin indicate full marks. Candidates are required to give their answers in their own words as far as practicable.",
        },
        sections: [
          {
            title: "Group — C",
            items: [
              {
                numberLabel: "4. (a)",
                text: "Compare distance-vector routing (RIP) and link-state routing (OSPF). How does split horizon mitigate the count-to-infinity problem?",
                marks: 8,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
  {
    id: "pcc-cs301-cse-2024-mid",
    subjectCode: "PCC-CS301",
    subjectName: "Data Structures & Algorithms",
    relatedSubjectCode: "PCC-CS301",
    branch: "CSE",
    semester: 3,
    examType: "Mid Sem",
    year: 2024,
    session: "Odd 2024",
    timeAllotted: "1.5 Hours",
    fullMarks: 30,
    pdfFileName: "PCC-CS301_DSA_CSE_Sem3_2024_MidSem.pdf",
    pages: [
      {
        pageNumber: 1,
        universityHeader: {
          university: "MAULANA ABUL KALAM AZAD UNIVERSITY OF TECHNOLOGY, WEST BENGAL",
          paperCode: "PCC-CS301",
          subjectTitle: "DATA STRUCTURES & ALGORITHMS",
          timeAllotted: "1.5 Hours",
          fullMarks: 30,
          generalInstruction:
            "Answer any three questions. Figures in the margin indicate full marks.",
        },
        sections: [
          {
            title: "Mid Semester Examination",
            items: [
              {
                numberLabel: "1.",
                text: "Explain AVL tree rotations (LL, RR, LR, RL) and insert the keys 30, 20, 40, 10, 25, 5 into an initially empty AVL tree.",
                marks: 10,
              },
            ],
          },
        ],
        isEndOfPaper: true,
      },
    ],
  },
];

export const EXTRACTED_QUESTIONS: ExtractedQuestion[] = [
  // Machine Learning — Module 1: Supervised Learning
  {
    id: "ml-q3a-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q3 (a)",
    marks: 5,
    text: "Explain the bias-variance tradeoff in supervised learning. How does model complexity affect bias and variance, and what techniques can be used to mitigate high variance (overfitting) in linear regression models?",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: [
      "pcc-cs701-cse-2023-end",
      "pec-ai502-aiml-2022-end",
      "pec-it602-it-2023-end",
    ],
    aiAnswer: {
      structuredForMarks: 5,
      sections: [
        {
          heading: "1. Bias-Variance Tradeoff:",
          body: "Total expected prediction error decomposes into irreducible error, squared bias, and variance. Bias is the error from erroneous assumptions in the learning algorithm (underfitting), whereas Variance is the error from sensitivity to small fluctuations in the training set (overfitting).",
        },
        {
          heading: "2. Effect of Model Complexity:",
          body: "As model complexity increases (e.g., higher-degree polynomial features), bias decreases because the model can fit complex patterns, while variance increases because the model begins fitting noise in the training data.",
        },
        {
          heading: "3. Mitigating High Variance in Linear Regression:",
          body: "",
          bullets: [
            "Regularization: Apply L2 (Ridge) or L1 (Lasso) penalty terms to constrain coefficient magnitudes.",
            "Feature Selection / Dimensionality Reduction: Remove irrelevant or collinear predictors.",
            "Cross-Validation & More Training Data: Use k-fold cross-validation to tune hyperparameters and increase sample size to stabilize parameter estimates.",
          ],
        },
      ],
    },
  },
  {
    id: "ml-q2b-aiml-2022",
    paperId: "pec-ai502-aiml-2022-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q2 (b)",
    marks: 10,
    text: "Derive the normal equation for Ordinary Least Squares (OLS) linear regression. Compare the computational complexity of solving OLS via the normal equation versus Gradient Descent for large feature spaces.",
    sourceBranch: "AIML",
    sourceSemester: 5,
    sourceExamType: "End Sem",
    sourceYear: 2022,
    verificationStatus: "verified",
    appearedPaperIds: ["pec-ai502-aiml-2022-end", "pcc-cs701-cse-2023-end"],
    aiAnswer: {
      structuredForMarks: 10,
      sections: [
        {
          heading: "Normal Equation Derivation:",
          body: "Setting the gradient of the squared error cost function J(θ) = (Xθ − y)ᵀ(Xθ − y) with respect to θ to zero yields 2Xᵀ(Xθ − y) = 0, so XᵀXθ = Xᵀy and θ = (XᵀX)⁻¹Xᵀy.",
        },
        {
          heading: "Complexity Comparison:",
          body: "Computing (XᵀX)⁻¹ requires O(n³) time where n is the number of features, which becomes slow for large n (e.g., n > 10,000). Batch Gradient Descent requires O(k·m·n) over k iterations and m samples, scaling cleanly to high-dimensional feature spaces.",
        },
      ],
    },
  },
  {
    id: "ml-q5a-it-2023",
    paperId: "pec-it602-it-2023-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q5 (a)",
    marks: 5,
    text: "Why is Logistic Regression preferred over Linear Regression for binary classification problems? Write down the sigmoid activation function and the binary cross-entropy loss function.",
    sourceBranch: "IT",
    sourceSemester: 6,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "high-confidence-topic-match",
    appearedPaperIds: ["pec-it602-it-2023-end"],
    aiAnswer: {
      structuredForMarks: 5,
      sections: [
        {
          body: "Linear regression outputs unbounded values and is sensitive to outliers, which shifts the decision boundary. Logistic regression maps predictions to probabilities in (0, 1) using σ(z) = 1 / (1 + e⁻ᶻ) and optimizes the convex binary cross-entropy loss: L = −[y log(p) + (1 − y) log(1 − p)].",
        },
      ],
    },
  },
  {
    id: "ml-q1i-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q1 (i)",
    marks: 1,
    text: "What is the difference between supervised and unsupervised learning?",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },
  {
    id: "ml-q1ii-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q1 (ii)",
    marks: 1,
    text: "Define overfitting in the context of machine learning models.",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },
  {
    id: "ml-q2b-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q2 (b)",
    marks: 5,
    text: "Derive the gradient descent update rule for linear regression.",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },
  {
    id: "ml-q4a-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 2,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q4 (a)",
    marks: 8,
    text: "Explain the working principle of Support Vector Machines (SVM). What is the role of kernel trick?",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },
  {
    id: "ml-q4b-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 2,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-1",
    moduleTitle: "Module 1: Supervised Learning",
    questionNumber: "Q4 (b)",
    marks: 7,
    text: "Differentiate between hard margin and soft margin SVM.",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },

  // Machine Learning — Module 2: Decision Trees & Ensemble Methods
  {
    id: "ml-q3-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-2",
    moduleTitle: "Module 2: Decision Trees & Ensemble Methods",
    questionNumber: "Q3",
    marks: 5,
    text: "Explain how Information Gain and Entropy are used to select the root node in ID3 Decision Tree algorithm.",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
    aiAnswer: {
      structuredForMarks: 5,
      sections: [
        {
          heading: "Entropy & Information Gain:",
          body: "Entropy H(S) = −∑ pᵢ log₂(pᵢ) measures impurity in dataset S. Information Gain IG(S, A) = H(S) − ∑ (|Sᵥ|/|S|) H(Sᵥ) measures the expected reduction in entropy after splitting on attribute A. ID3 selects the attribute with the highest Information Gain as the root node.",
        },
      ],
    },
  },
  {
    id: "ml-q4a-aiml-2022",
    paperId: "pec-ai502-aiml-2022-end",
    pageNumber: 1,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-2",
    moduleTitle: "Module 2: Decision Trees & Ensemble Methods",
    questionNumber: "Q4 (a)",
    marks: 5,
    text: "Explain Random Forest bagging and out-of-bag error estimation with an illustrative example.",
    sourceBranch: "AIML",
    sourceSemester: 5,
    sourceExamType: "End Sem",
    sourceYear: 2022,
    verificationStatus: "verified",
    appearedPaperIds: ["pec-ai502-aiml-2022-end"],
  },

  // Machine Learning — Module 3: Neural Networks & Backpropagation
  {
    id: "ml-q6a-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 3,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-3",
    moduleTitle: "Module 3: Neural Networks & Backpropagation",
    questionNumber: "Q6 (a)",
    marks: 10,
    text: "Explain the Backpropagation algorithm in a Multi-Layer Perceptron (MLP).",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },

  // Machine Learning — Module 4: Unsupervised Learning & Clustering
  {
    id: "ml-q5a-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 2,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-4",
    moduleTitle: "Module 4: Unsupervised Learning & Clustering",
    questionNumber: "Q5 (a)",
    marks: 8,
    text: "Describe the K-Means clustering algorithm step by step.",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },
  {
    id: "ml-q6b-cse-2023",
    paperId: "pcc-cs701-cse-2023-end",
    pageNumber: 3,
    subjectCode: "PEC-AI601",
    moduleId: "ml-mod-4",
    moduleTitle: "Module 4: Unsupervised Learning & Clustering",
    questionNumber: "Q6 (b)",
    marks: 5,
    text: "Write a short note on Principal Component Analysis (PCA) for dimensionality reduction.",
    sourceBranch: "CSE",
    sourceSemester: 7,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cse-2023-end"],
  },

  // DBMS
  {
    id: "dbms-q2a-cse-2023",
    paperId: "pcc-cs501-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PCC-CS501",
    moduleId: "dbms-mod-2",
    moduleTitle: "Module 2: Normalization & Functional Dependencies",
    questionNumber: "Q2 (a)",
    marks: 5,
    text: "Define Boyce-Codd Normal Form (BCNF). How is BCNF stricter than 3NF? Illustrate with a relational schema example.",
    sourceBranch: "CSE",
    sourceSemester: 5,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs501-cse-2023-end"],
    aiAnswer: {
      structuredForMarks: 5,
      sections: [
        {
          body: "A relation R is in BCNF if for every non-trivial functional dependency X → Y, X is a superkey of R. Unlike 3NF, BCNF does not allow prime attributes on the right-hand side to justify a non-superkey determinant.",
        },
      ],
    },
  },
  {
    id: "dbms-q4a-cse-2023",
    paperId: "pcc-cs501-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PCC-CS501",
    moduleId: "dbms-mod-3",
    moduleTitle: "Module 3: Transactions, Concurrency & Recovery",
    questionNumber: "Q4 (a)",
    marks: 10,
    text: "Explain ACID properties of a transaction and describe conflict serializability using a precedence graph.",
    sourceBranch: "CSE",
    sourceSemester: 5,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs501-cse-2023-end"],
  },

  // Operating Systems
  {
    id: "os-q3a-cse-2023",
    paperId: "pcc-cs401-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PCC-CS401",
    moduleId: "os-mod-2",
    moduleTitle: "Module 2: Deadlocks & Synchronization",
    questionNumber: "Q3 (a)",
    marks: 8,
    text: "State the four necessary conditions for a deadlock to occur. Explain how Banker's algorithm avoids deadlock.",
    sourceBranch: "CSE",
    sourceSemester: 4,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs401-cse-2023-end"],
  },
  {
    id: "os-q5b-cse-2023",
    paperId: "pcc-cs401-cse-2023-end",
    pageNumber: 1,
    subjectCode: "PCC-CS401",
    moduleId: "os-mod-3",
    moduleTitle: "Module 3: Memory Management & Virtual Memory",
    questionNumber: "Q5 (b)",
    marks: 5,
    text: "Explain Belady's anomaly in page replacement algorithms with a reference string example for FIFO.",
    sourceBranch: "CSE",
    sourceSemester: 4,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs401-cse-2023-end"],
  },

  // Compiler Design
  {
    id: "cd-q2a-it-2023",
    paperId: "pcc-cs601-it-2023-end",
    pageNumber: 1,
    subjectCode: "PCC-CS601",
    moduleId: "cd-mod-2",
    moduleTitle: "Module 2: Syntax Analysis (LL & LR Parsers)",
    questionNumber: "Q2 (a)",
    marks: 5,
    text: "Differentiate between LL(1) and LALR(1) parsers. Explain left recursion elimination with an example grammar.",
    sourceBranch: "IT",
    sourceSemester: 6,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs601-it-2023-end"],
  },

  // Computer Networks
  {
    id: "cn-q4a-ece-2023",
    paperId: "pcc-cs701-cn-ece-2023-end",
    pageNumber: 1,
    subjectCode: "PCC-CS701",
    moduleId: "cn-mod-2",
    moduleTitle: "Module 2: Network Layer & Routing Protocols",
    questionNumber: "Q4 (a)",
    marks: 8,
    text: "Compare distance-vector routing (RIP) and link-state routing (OSPF). How does split horizon mitigate the count-to-infinity problem?",
    sourceBranch: "ECE",
    sourceSemester: 6,
    sourceExamType: "End Sem",
    sourceYear: 2023,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs701-cn-ece-2023-end"],
  },

  // DSA
  {
    id: "dsa-q1-cse-2024",
    paperId: "pcc-cs301-cse-2024-mid",
    pageNumber: 1,
    subjectCode: "PCC-CS301",
    moduleId: "dsa-mod-2",
    moduleTitle: "Module 2: Trees, Heaps & Graphs",
    questionNumber: "Q1",
    marks: 10,
    text: "Explain AVL tree rotations (LL, RR, LR, RL) and insert the keys 30, 20, 40, 10, 25, 5 into an initially empty AVL tree.",
    sourceBranch: "CSE",
    sourceSemester: 3,
    sourceExamType: "Mid Sem",
    sourceYear: 2024,
    verificationStatus: "verified",
    appearedPaperIds: ["pcc-cs301-cse-2024-mid"],
  },
];

export function formatOrdinalSemester(sem: number): string {
  const mod10 = sem % 10;
  const mod100 = sem % 100;
  if (mod10 === 1 && mod100 !== 11) return `${sem}st Sem`;
  if (mod10 === 2 && mod100 !== 12) return `${sem}nd Sem`;
  if (mod10 === 3 && mod100 !== 13) return `${sem}rd Sem`;
  return `${sem}th Sem`;
}

export function getSubjectByCode(code: string): Subject | undefined {
  const normalized = decodeURIComponent(code).toUpperCase();
  return (
    SUBJECTS.find((s) => s.code.toUpperCase() === normalized) ??
    SUBJECTS.find((s) =>
      s.offerings.some(
        (offering) => offering.offeringCode?.toUpperCase() === normalized
      )
    )
  );
}

export function getModulesForSubject(subjectCode: string): SyllabusModule[] {
  return SYLLABUS_MODULES.filter((m) => m.subjectCode === subjectCode).sort(
    (a, b) => a.order - b.order
  );
}

export function getQuestionsForSubject(
  subjectCode: string
): ExtractedQuestion[] {
  return EXTRACTED_QUESTIONS.filter((q) => q.subjectCode === subjectCode);
}

export function getPaperById(paperId: string): QuestionPaper | undefined {
  return QUESTION_PAPERS.find((p) => p.id === paperId);
}

export function getQuestionsForPaper(paperId: string): ExtractedQuestion[] {
  return EXTRACTED_QUESTIONS.filter((q) => q.paperId === paperId);
}

export function getPapersByIds(paperIds: string[]): QuestionPaper[] {
  const idSet = new Set(paperIds);
  return QUESTION_PAPERS.filter((p) => idSet.has(p.id)).sort(
    (a, b) => b.year - a.year
  );
}
