/** The Help page's questions and answers (app/(teacher)/help). Keep the
 * answers short and true to how the app works today. */

export interface FaqItem {
  question: string;
  answer: string;
}

export interface FaqSection {
  title: string;
  items: FaqItem[];
}

export const FAQ_SECTIONS: FaqSection[] = [
  {
    title: "Getting started",
    items: [
      {
        question: "How do I create a course?",
        answer:
          "On the Dashboard, click Add Course and enter the course's full name, abbreviation and course ID. The course then appears as a card; open it to add classes.",
      },
      {
        question: "How do I add a class?",
        answer:
          "Open a course and click Add Class. It takes two steps. Step 1: enter the class details (name, academic year, semester, division). Step 2: upload the course policy PDF and wait for it to be read. If you stop after step 1, the class is kept as a draft and you can continue it later from the course page.",
      },
      {
        question: "What is the course policy used for?",
        answer:
          "The course policy gives the app the course outcomes (COs), program outcomes (POs and PSOs), the CO-PO mapping and the assessment scheme. Question papers are matched against its course outcomes, and the class's assessment cards are created from its assessment scheme.",
      },
    ],
  },
  {
    title: "Assessments",
    items: [
      {
        question: "Where do the assessment cards come from?",
        answer:
          "They are created automatically from the course policy's assessment scheme, one card per component (for example Class Test 1, Mini Project, TEE). If the policy has no readable scheme you get a warning and no cards are created; add them yourself in that case.",
      },
      {
        question: "How do I add or edit an assessment?",
        answer:
          "On the class page, click Add Assessment and fill in the name, type, total marks and date. To change or delete one, open the menu on its card and choose Edit or Delete.",
      },
      {
        question: "What is the difference between marks-only and question-paper assessments?",
        answer:
          "Mid-Term, Quiz and Final Exam assessments need a question paper first, so marks can be matched to questions and course outcomes; student marks are locked until the questions are saved. Project, Assignment, Lab Exam, Research, Presentation and Tutorial assessments are marks-only: you upload just the marks sheet.",
      },
    ],
  },
  {
    title: "Uploads",
    items: [
      {
        question: "Why does an upload take so long?",
        answer:
          "Course policies and question papers are read by an AI model running on this computer. A course policy can take a few minutes. Extraction runs in the background and the page shows each step as it happens: you can leave the page or close the tab, and the progress (or the finished result) is there when you come back.",
      },
      {
        question: 'What does "AI service unavailable" mean?',
        answer:
          "The app reads documents with Ollama, which must be running on the machine with its model installed. Nothing was saved. Start Ollama, then press Retry.",
      },
      {
        question: "Which file types can I upload?",
        answer:
          "Course policies and question papers must be PDF files. Student marks must be an Excel .xlsx file. The old .xls format is not supported: open the file in Excel, save it as .xlsx and upload that.",
      },
    ],
  },
  {
    title: "Replace & delete rules",
    items: [
      {
        question: "What happens when I replace a course policy, question paper or marks sheet?",
        answer:
          "Replacing deletes whatever depends on the old file. A new course policy deletes the class's assessments, questions, marks, students, calculations and reports. A new question paper deletes that assessment's questions, marks, calculations and reports. A new marks sheet deletes that assessment's marks, calculations and reports. The new file is read first; if that fails, nothing is deleted.",
      },
      {
        question: "What happens when I delete a course, class or assessment?",
        answer:
          "Everything under it is deleted too. Deleting a course removes all its classes; deleting a class removes its course policy and assessments; deleting an assessment removes its questions, marks, calculations and reports. This cannot be undone.",
      },
      {
        question: "Why do I have to type a name to confirm?",
        answer:
          "Deleting, and replacing a course policy or question paper, removes data permanently. Typing the name makes sure the right item is being removed. The dialog also lists how many records will be deleted.",
      },
    ],
  },
  {
    title: "Verification",
    items: [
      {
        question: 'What do "Verified" and "Not verified" mean?',
        answer:
          "Every course policy and question paper starts as Not verified (grey badge), because it was read by AI and may contain mistakes. After checking it, click Mark as verified; the badge turns green and shows who verified it and when. Reopen puts it back to Not verified. Replacing the file also resets it.",
      },
      {
        question: "Should I verify before generating attainment?",
        answer:
          "Yes. Check the course outcomes, the CO-PO mapping and the extracted questions, then mark the course policy and question paper as verified before you generate. The app does not block generating yet, so this check is your responsibility.",
      },
    ],
  },
  {
    title: "Attainment & reports",
    items: [
      {
        question: "How do I generate attainment?",
        answer:
          "Open an assessment. Once its questions (if it needs a question paper) and student marks are saved, the Generate Attainment button appears. Click it to calculate CO attainment; the results show in the statistics, charts and tables on the same page.",
      },
      {
        question: "How do I download the report?",
        answer:
          "After generating, use Download on the assessment page to get the Excel attainment report. If you replace the question paper or marks afterwards, generate again before downloading.",
      },
    ],
  },
  {
    title: "Account",
    items: [
      {
        question: "How do I change my password?",
        answer:
          "Click your profile icon in the top bar to open the Profile page. Under Change password, enter the new password twice and click Update password.",
      },
      {
        question: "How do I sign out?",
        answer: "Open the Profile page, click Sign out and confirm.",
      },
      {
        question: "Why can't I see another teacher's courses?",
        answer:
          "Teachers see only the courses they created, and everything under them. Only an admin can see every course.",
      },
    ],
  },
];
