"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import Link from "next/link";
import {
  BarChart3,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  FileUp,
  LogOut,
  Maximize2,
  Minimize2,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  apiFetch,
  getApiBaseUrl,
  type ApiAdminAnalyticsSummary,
  type ApiAdminUser,
  type ApiAiAnswer,
  type ApiBranch,
  type ApiExtractedQuestion,
  type ApiExtractedSemesterSubjectDraft,
  type ApiPaper,
  type ApiSemesterSyllabusApproveResponse,
  type ApiSemesterSyllabusExtractionResponse,
  type ApiSimilarityReview,
  type ApiSubject,
  type ApiSyllabusTopic,
  type ApiSyllabusVersion,
  type ApiTopicMappingReview,
} from "@/lib/api";

type AdminTab = "papers" | "subjects" | "review" | "analytics";

interface EditableSemesterSubjectDraft extends ApiExtractedSemesterSubjectDraft {
  selected: boolean;
}

interface BatchPaperQueueItem {
  localId: string;
  file: File;
  examType: string;
  examYear: string;
  session: string;
  fullMarks: string;
  status: "pending" | "uploading" | "done" | "error";
  detail?: string;
}

function inferYearFromFilename(filename: string): string {
  const match = filename.match(/\b(199\d|20[0-4]\d)\b/);
  return match ? match[1] : "2024";
}

const ACCEPTED_SYLLABUS_TYPES =
  "application/pdf,.pdf,image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp";
const MAX_UPLOAD_BYTES = 20 * 1024 * 1024; // Matches backend MAX_PDF_UPLOAD_BYTES (20 MB)

function validateUploadByteSize(
  files: File[],
  options: { cumulative?: boolean } = {}
): string | null {
  for (const file of files) {
    if (file.size > MAX_UPLOAD_BYTES) {
      const sizeMb = (file.size / (1024 * 1024)).toFixed(1);
      return `File "${file.name}" (${sizeMb} MB) exceeds the 20 MB upload limit.`;
    }
  }
  if (options.cumulative && files.length > 1) {
    const total = files.reduce((sum, f) => sum + f.size, 0);
    if (total > MAX_UPLOAD_BYTES) {
      const totalMb = (total / (1024 * 1024)).toFixed(1);
      return `Selected files total ${totalMb} MB, exceeding the 20 MB upload limit.`;
    }
  }
  return null;
}

function isPdfFile(file: File): boolean {
  return (
    file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")
  );
}

function isImageFile(file: File): boolean {
  const lower = file.name.toLowerCase();
  return (
    file.type.startsWith("image/") ||
    lower.endsWith(".png") ||
    lower.endsWith(".jpg") ||
    lower.endsWith(".jpeg") ||
    lower.endsWith(".webp")
  );
}

export function AdminDashboardClient() {
  const [authChecked, setAuthChecked] = useState(false);
  const [adminUser, setAdminUser] = useState<ApiAdminUser | null>(null);
  const [authToken, setAuthToken] = useState<string | null>(null);

  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");
  const [loginError, setLoginError] = useState<string | null>(null);
  const [loginSubmitting, setLoginSubmitting] = useState(false);

  const [activeTab, setActiveTab] = useState<AdminTab>("papers");
  const [collapsedSections, setCollapsedSections] = useState<
    Record<string, boolean>
  >({});
  const [expandedSyllabusIds, setExpandedSyllabusIds] = useState<
    Record<string, boolean>
  >({});
  const [editingTopicId, setEditingTopicId] = useState<string | null>(null);
  const [editingTopicTitle, setEditingTopicTitle] = useState("");
  const [editingTopicDesc, setEditingTopicDesc] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Core data
  const [branches, setBranches] = useState<ApiBranch[]>([]);
  const [subjects, setSubjects] = useState<ApiSubject[]>([]);
  const [papers, setPapers] = useState<ApiPaper[]>([]);
  const [mappingReviews, setMappingReviews] = useState<ApiTopicMappingReview[]>([]);
  const [similarityReviews, setSimilarityReviews] = useState<ApiSimilarityReview[]>([]);
  const [answerReviews, setAnswerReviews] = useState<ApiAiAnswer[]>([]);
  const [answerStatusFilter, setAnswerStatusFilter] = useState<string>("ai_generated");
  const [analytics, setAnalytics] = useState<ApiAdminAnalyticsSummary | null>(null);

  // Upload PYQ + inline syllabus state
  const [selectedExistingSubject, setSelectedExistingSubject] = useState("");
  const [pyqBranch, setPyqBranch] = useState("CSE");
  const [pyqSemester, setPyqSemester] = useState("7");
  const [pyqSubjectCode, setPyqSubjectCode] = useState("");
  const [pyqSubjectName, setPyqSubjectName] = useState("");
  const [autoCreateSubject, setAutoCreateSubject] = useState(true);
  const [autoExtractAndMap, setAutoExtractAndMap] = useState(true);

  const [batchQueue, setBatchQueue] = useState<BatchPaperQueueItem[]>([]);
  const [uploadingPyq, setUploadingPyq] = useState(false);

  // Inline syllabus attachment inside Tab 1
  const [includeInlineSyllabus, setIncludeInlineSyllabus] = useState(false);
  const [inlineSyllabusMode, setInlineSyllabusMode] = useState<"file" | "text">("file");
  const [inlineSyllabusVersion, setInlineSyllabusVersion] = useState("MAKAUT R23");
  const [inlineSyllabusFiles, setInlineSyllabusFiles] = useState<File[]>([]);
  const inlineSyllabusInputRef = useRef<HTMLInputElement | null>(null);
  const [inlineSyllabusText, setInlineSyllabusText] = useState("");

  // Branch & Subject forms (Tab 2)
  const [newBranchCode, setNewBranchCode] = useState("");
  const [newBranchName, setNewBranchName] = useState("");
  const [newSubjCode, setNewSubjCode] = useState("");
  const [newSubjName, setNewSubjName] = useState("");
  const [newOfferings, setNewOfferings] = useState<
    { branch_code: string; semester_number: number; offering_code: string }[]
  >([{ branch_code: "CSE", semester_number: 5, offering_code: "" }]);

  // Syllabus form (Tab 2)
  const [syllabusSubjectCode, setSyllabusSubjectCode] = useState("");
  const [syllabusVersionLabel, setSyllabusVersionLabel] = useState("MAKAUT R23");
  const [syllabusEffectiveYear, setSyllabusEffectiveYear] = useState("2023");
  const [syllabusFiles, setSyllabusFiles] = useState<File[]>([]);
  const syllabusInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadingSyllabus, setUploadingSyllabus] = useState(false);
  const [syllabusText, setSyllabusText] = useState(
    "Module 1: Supervised Learning | Bias-variance tradeoff, Linear Regression, Logistic Regression\nModule 2: Decision Trees & Ensemble Methods | ID3, Entropy, Information Gain, Random Forest"
  );
  const [selectedSubjectSyllabi, setSelectedSubjectSyllabi] = useState<
    ApiSyllabusVersion[]
  >([]);
  const [inlineSubjectSyllabi, setInlineSubjectSyllabi] = useState<
    ApiSyllabusVersion[]
  >([]);

  // Whole-semester syllabus upload & staged review state (Tab 2)
  const [semesterBranch, setSemesterBranch] = useState("CSE");
  const [semesterNumber, setSemesterNumber] = useState("5");
  const [semesterVersionLabel, setSemesterVersionLabel] = useState("MAKAUT R23");
  const [semesterEffectiveYear, setSemesterEffectiveYear] = useState("2023");
  const [semesterFiles, setSemesterFiles] = useState<File[]>([]);
  const semesterInputRef = useRef<HTMLInputElement | null>(null);
  const [extractingSemester, setExtractingSemester] = useState(false);
  const [approvingSemester, setApprovingSemester] = useState(false);
  const [semesterExtractionMeta, setSemesterExtractionMeta] = useState<{
    storageKey: string;
    pageCount: number;
    classification: string;
    branchCode: string;
    semesterNum: number;
    versionLabel: string;
    effectiveYear: number | null;
  } | null>(null);
  const [semesterDrafts, setSemesterDrafts] = useState<
    EditableSemesterSubjectDraft[]
  >([]);

  // Extracted questions review (Tab 3)
  const [reviewPaperId, setReviewPaperId] = useState("");
  const [reviewQuestions, setReviewQuestions] = useState<ApiExtractedQuestion[]>([]);

  const matchedSubjectRecord = useMemo(() => {
    const code = pyqSubjectCode.trim().toUpperCase();
    if (!code) return null;
    return (
      subjects.find((s) => s.official_code === code) ??
      subjects.find((s) =>
        s.offerings.some((o) => o.offering_code === code)
      ) ??
      null
    );
  }, [subjects, pyqSubjectCode]);

  const loadDashboardData = useCallback(
    async (token: string | null) => {
      try {
        const [b, s, p, m, sim, ans, anl] = await Promise.all([
          apiFetch<ApiBranch[]>("/api/branches", { token }),
          apiFetch<ApiSubject[]>("/api/subjects", { token }),
          apiFetch<ApiPaper[]>("/api/admin/papers", { token }),
          apiFetch<ApiTopicMappingReview[]>("/api/admin/reviews/mappings", { token }),
          apiFetch<ApiSimilarityReview[]>("/api/admin/reviews/similarity", { token }),
          apiFetch<ApiAiAnswer[]>(
            `/api/admin/reviews/answers?status_filter=${answerStatusFilter}`,
            { token }
          ),
          apiFetch<ApiAdminAnalyticsSummary>("/api/admin/analytics/summary", { token }),
        ]);
        setBranches(b);
        setSubjects(s);
        setPapers(p);
        setMappingReviews(m);
        setSimilarityReviews(sim);
        setAnswerReviews(ans);
        setAnalytics(anl);

        if (b.length > 0 && !b.some((br) => br.code === pyqBranch)) {
          setPyqBranch(b[0].code);
        }
        if (s.length > 0 && !syllabusSubjectCode) {
          setSyllabusSubjectCode(s[0].official_code);
        }
        if (p.length > 0 && !reviewPaperId) {
          setReviewPaperId(p[0].id);
        }
      } catch (err) {
        setErrorMessage(
          err instanceof Error ? err.message : "Failed to load admin data."
        );
      }
    },
    [answerStatusFilter, pyqBranch, syllabusSubjectCode, reviewPaperId]
  );

  useEffect(() => {
    let active = true;
    async function checkSession() {
      try {
        const res = await fetch("/api/admin-session/me", {
          method: "GET",
          credentials: "same-origin",
          cache: "no-store",
        });
        if (!res.ok) {
          throw new Error("Session unavailable");
        }
        const data = (await res.json()) as {
          admin: ApiAdminUser;
          access_token: string;
        };
        if (!active) return;
        setAuthToken(data.access_token || null);
        setAdminUser(data.admin);
      } catch {
        if (!active) return;
        setAuthToken(null);
        setAdminUser(null);
      } finally {
        if (active) setAuthChecked(true);
      }
    }
    void checkSession();
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!adminUser) return;
    let active = true;
    const timer = setTimeout(() => {
      if (active) {
        void loadDashboardData(authToken);
      }
    }, 0);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [adminUser, authToken, loadDashboardData]);

  useEffect(() => {
    if (!adminUser || !reviewPaperId) return;
    let active = true;
    apiFetch<ApiExtractedQuestion[]>(
      `/api/admin/papers/${reviewPaperId}/questions`,
      { token: authToken }
    )
      .then((qs) => {
        if (active) setReviewQuestions(qs);
      })
      .catch(() => {
        if (active) setReviewQuestions([]);
      });
    return () => {
      active = false;
    };
  }, [adminUser, authToken, reviewPaperId]);

  useEffect(() => {
    if (!adminUser || !syllabusSubjectCode) return;
    let active = true;
    apiFetch<ApiSyllabusVersion[]>(
      `/api/subjects/${encodeURIComponent(syllabusSubjectCode)}/syllabi`,
      { token: authToken }
    )
      .then((list) => {
        if (active) setSelectedSubjectSyllabi(list);
      })
      .catch(() => {
        if (active) setSelectedSubjectSyllabi([]);
      });
    return () => {
      active = false;
    };
  }, [adminUser, authToken, syllabusSubjectCode]);

  const visibleSubjectSyllabi = syllabusSubjectCode ? selectedSubjectSyllabi : [];
  const visibleInlineSyllabi = matchedSubjectRecord ? inlineSubjectSyllabi : [];
  const visibleReviewQuestions = reviewPaperId ? reviewQuestions : [];

  useEffect(() => {
    if (!adminUser || !matchedSubjectRecord) return;
    let active = true;
    apiFetch<ApiSyllabusVersion[]>(
      `/api/subjects/${encodeURIComponent(matchedSubjectRecord.official_code)}/syllabi`,
      { token: authToken }
    )
      .then((list) => {
        if (active) setInlineSubjectSyllabi(list);
      })
      .catch(() => {
        if (active) setInlineSubjectSyllabi([]);
      });
    return () => {
      active = false;
    };
  }, [adminUser, authToken, matchedSubjectRecord]);

  function clearAlerts() {
    setStatusMessage(null);
    setErrorMessage(null);
  }

  function toggleSection(sectionKey: string) {
    setCollapsedSections((prev) => ({
      ...prev,
      [sectionKey]: !prev[sectionKey],
    }));
  }

  function toggleSyllabusExpand(syllabusId: string) {
    setExpandedSyllabusIds((prev) => ({
      ...prev,
      [syllabusId]: !prev[syllabusId],
    }));
  }

  function startEditingTopic(topic: ApiSyllabusTopic) {
    setEditingTopicId(topic.id);
    setEditingTopicTitle(topic.title);
    setEditingTopicDesc(topic.description ?? "");
  }

  async function handleSaveSyllabusTopic(
    syllabusId: string,
    topicId: string
  ) {
    clearAlerts();
    try {
      const updated = await apiFetch<ApiSyllabusTopic>(
        `/api/admin/syllabi/topics/${topicId}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            title: editingTopicTitle,
            description: editingTopicDesc,
          }),
          token: authToken,
        }
      );
      const applyUpdate = (list: ApiSyllabusVersion[]) =>
        list.map((sv) =>
          sv.id === syllabusId
            ? {
                ...sv,
                topics: sv.topics.map((t) =>
                  t.id === updated.id ? updated : t
                ),
              }
            : sv
        );
      setSelectedSubjectSyllabi(applyUpdate);
      setInlineSubjectSyllabi(applyUpdate);
      setEditingTopicId(null);
      setStatusMessage(`Updated "${updated.title}".`);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not update syllabus topic."
      );
    }
  }

  function handleSelectExistingSubject(code: string) {
    setSelectedExistingSubject(code);
    if (!code) return;
    const found = subjects.find((s) => s.official_code === code);
    if (found) {
      setPyqSubjectCode(found.official_code);
      setPyqSubjectName(found.official_name);
      if (found.offerings[0]) {
        setPyqBranch(found.offerings[0].branch_code);
        setPyqSemester(String(found.offerings[0].semester_number));
      }
    }
  }

  function handleAddFilesToBatch(fileList: FileList | null) {
    if (!fileList || fileList.length === 0) return;
    const incoming = Array.from(fileList);
    const oversizedErrors: string[] = [];
    const acceptedFiles: File[] = [];
    for (const file of incoming) {
      const sizeErr = validateUploadByteSize([file]);
      if (sizeErr) {
        oversizedErrors.push(sizeErr);
      } else {
        acceptedFiles.push(file);
      }
    }
    if (oversizedErrors.length > 0) {
      setErrorMessage(oversizedErrors.join(" "));
    }
    if (acceptedFiles.length === 0) return;
    const newItems: BatchPaperQueueItem[] = acceptedFiles.map(
      (file, idx) => ({
        localId: `${Date.now()}-${idx}-${file.name}`,
        file,
        examType: "End Sem",
        examYear: inferYearFromFilename(file.name),
        session: "",
        fullMarks: "70",
        status: "pending",
      })
    );
    setBatchQueue((prev) => [...prev, ...newItems]);
  }

  function updateBatchItem(
    localId: string,
    patch: Partial<BatchPaperQueueItem>
  ) {
    setBatchQueue((prev) =>
      prev.map((item) =>
        item.localId === localId ? { ...item, ...patch } : item
      )
    );
  }

  function removeBatchItem(localId: string) {
    setBatchQueue((prev) => prev.filter((item) => item.localId !== localId));
  }

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setLoginError(null);
    setLoginSubmitting(true);
    try {
      const res = await fetch("/api/admin-session/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        cache: "no-store",
        body: JSON.stringify({ email: loginEmail, password: loginPassword }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : `Login failed (${res.status})`
        );
      }
      const typed = data as { access_token: string; admin: ApiAdminUser };
      setAuthToken(typed.access_token);
      setAdminUser(typed.admin);
      setLoginPassword("");
    } catch (err) {
      setLoginError(
        err instanceof Error ? err.message : "Invalid admin credentials."
      );
    } finally {
      setLoginSubmitting(false);
    }
  }

  async function handleLogout() {
    try {
      const headers: Record<string, string> = {};
      if (authToken) {
        headers.Authorization = `Bearer ${authToken}`;
      }
      await fetch("/api/admin-session/logout", {
        method: "POST",
        headers,
        credentials: "same-origin",
        cache: "no-store",
      });
    } catch {
      // ignore logout error
    }
    setAuthToken(null);
    setAdminUser(null);
  }

  async function handleOpenSyllabusSourcePdf(syllabusVersionId: string) {
    setErrorMessage(null);
    const previewTab = window.open("", "_blank");
    try {
      const headers: Record<string, string> = {};
      if (authToken) {
        headers.Authorization = `Bearer ${authToken}`;
      }
      const res = await fetch(
        `${getApiBaseUrl()}/api/admin/syllabi/${encodeURIComponent(syllabusVersionId)}/pdf`,
        {
          method: "GET",
          headers,
          credentials: "include",
          cache: "no-store",
        }
      );
      if (!res.ok) {
        let message = `Unable to open syllabus PDF (${res.status})`;
        try {
          const errJson = await res.json();
          if (typeof errJson?.detail === "string") message = errJson.detail;
        } catch {
          // ignore
        }
        throw new Error(message);
      }
      const blob = await res.blob();
      const blobUrl = URL.createObjectURL(
        new Blob([blob], { type: "application/pdf" })
      );
      if (previewTab) {
        previewTab.location.href = blobUrl;
      } else {
        window.open(blobUrl, "_blank", "noopener,noreferrer");
      }
      setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000);
    } catch (err) {
      if (previewTab) previewTab.close();
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Unable to preview syllabus source PDF."
      );
    }
  }

  async function uploadSyllabusFileBatch(
    subjectCode: string,
    files: File[],
    versionLabel: string,
    effectiveYear?: string
  ): Promise<ApiSyllabusVersion> {
    if (files.length === 0) {
      throw new Error("Select a syllabus PDF or screenshot image first.");
    }
    const allPdf = files.every(isPdfFile);
    const allImg = files.every(isImageFile);
    if (!allPdf && !allImg) {
      throw new Error(
        "Upload either a single .pdf file OR one/more screenshot images (.png, .jpg, .webp) — do not mix PDF and images together."
      );
    }
    if (allPdf && files.length > 1) {
      throw new Error("Select a single syllabus PDF at a time (or select multiple screenshot images).");
    }
    const sizeErr = validateUploadByteSize(files, { cumulative: allImg });
    if (sizeErr) {
      throw new Error(sizeErr);
    }

    const sylForm = new FormData();
    sylForm.append("version_label", versionLabel.trim() || "MAKAUT R23");
    if (effectiveYear && effectiveYear.trim()) {
      sylForm.append("effective_year", effectiveYear.trim());
    }
    sylForm.append("is_active", "true");

    let endpoint: string;
    if (allPdf) {
      sylForm.append("file", files[0]);
      endpoint = `/api/admin/subjects/${encodeURIComponent(subjectCode)}/syllabi/upload-pdf`;
    } else {
      for (const img of files) {
        sylForm.append("files", img);
      }
      endpoint = `/api/admin/subjects/${encodeURIComponent(subjectCode)}/syllabi/upload-images`;
    }

    const created = await apiFetch<ApiSyllabusVersion>(endpoint, {
      method: "POST",
      body: sylForm,
      token: authToken,
    });
    setExpandedSyllabusIds((prev) => ({ ...prev, [created.id]: true }));
    return created;
  }

  async function handleUploadBatchAndSyllabus(e: FormEvent) {
    e.preventDefault();
    clearAlerts();

    const normalizedCode = pyqSubjectCode.trim().toUpperCase();
    const normalizedName = pyqSubjectName.trim();
    if (!normalizedCode || !normalizedName) {
      setErrorMessage("Enter Subject Code and Subject Name.");
      return;
    }

    if (batchQueue.length === 0 && !includeInlineSyllabus) {
      setErrorMessage("Add at least one PYQ PDF file (or attach a syllabus).");
      return;
    }

    setUploadingPyq(true);
    try {
      // 1. Auto-create subject + offering if not registered yet
      let targetSubjectCode = matchedSubjectRecord?.official_code ?? normalizedCode;
      if (!matchedSubjectRecord && autoCreateSubject) {
        const createdSubject = await apiFetch<ApiSubject>("/api/admin/subjects", {
          method: "POST",
          body: JSON.stringify({
            official_code: normalizedCode,
            official_name: normalizedName,
            offerings: [
              {
                branch_code: pyqBranch,
                semester_number: Number(pyqSemester),
                offering_code: null,
              },
            ],
          }),
          token: authToken,
        });
        targetSubjectCode = createdSubject.official_code;
      }

      // 2. Upload inline syllabus if requested
      let syllabusNote = "";
      if (includeInlineSyllabus) {
        if (inlineSyllabusMode === "file") {
          const inlineFilesToUpload =
            inlineSyllabusFiles.length > 0
              ? inlineSyllabusFiles
              : Array.from(inlineSyllabusInputRef.current?.files ?? []);
          const createdSyl = await uploadSyllabusFileBatch(
            targetSubjectCode,
            inlineFilesToUpload,
            inlineSyllabusVersion
          );
          syllabusNote = `Syllabus extracted (${createdSyl.topics.length} modules). `;
          setInlineSyllabusFiles([]);
          if (inlineSyllabusInputRef.current) {
            inlineSyllabusInputRef.current.value = "";
          }
          setInlineSubjectSyllabi((prev) => [createdSyl, ...prev]);
        } else {
          if (!inlineSyllabusText.trim()) {
            throw new Error("Paste syllabus text or module lines.");
          }
          const createdSyl = await apiFetch<ApiSyllabusVersion>(
            `/api/admin/subjects/${encodeURIComponent(targetSubjectCode)}/syllabi`,
            {
              method: "POST",
              body: JSON.stringify({
                version_label: inlineSyllabusVersion.trim() || "MAKAUT R23",
                is_active: true,
                raw_text: inlineSyllabusText,
              }),
              token: authToken,
            }
          );
          syllabusNote = `Syllabus saved (${createdSyl.topics.length} modules). `;
          setInlineSyllabusText("");
          setInlineSubjectSyllabi((prev) => [createdSyl, ...prev]);
        }
      }

      // 3. Upload each PYQ in the batch queue (multi-year support)
      let uploadedCount = 0;
      let lastUploadedId = "";

      for (const item of batchQueue) {
        if (item.status === "done") continue;
        updateBatchItem(item.localId, { status: "uploading", detail: "Uploading..." });

        try {
          const form = new FormData();
          form.append("file", item.file);
          form.append("branch_code", pyqBranch);
          form.append("semester_number", pyqSemester);
          form.append("subject_code", normalizedCode);
          form.append("subject_name", normalizedName);
          form.append("exam_type", item.examType.trim() || "End Sem");
          form.append("exam_year", item.examYear);
          if (item.session.trim()) form.append("session", item.session.trim());
          if (item.fullMarks.trim()) form.append("full_marks", item.fullMarks.trim());

          const uploaded = await apiFetch<ApiPaper>("/api/admin/papers/upload", {
            method: "POST",
            body: form,
            token: authToken,
          });
          uploadedCount++;
          lastUploadedId = uploaded.id;

          if (autoExtractAndMap) {
            updateBatchItem(item.localId, {
              status: "uploading",
              detail: "Extracting questions...",
            });
            const ext = await apiFetch<{
              extracted_count: number;
              ocr_pages: number;
            }>(`/api/admin/papers/${uploaded.id}/extract?force=true`, {
              method: "POST",
              token: authToken,
            });

            updateBatchItem(item.localId, {
              status: "uploading",
              detail: "Mapping to syllabus...",
            });
            const mapped = await apiFetch<{
              mappings_created: number;
              similarity_links_created: number;
            }>(`/api/admin/papers/${uploaded.id}/auto-map`, {
              method: "POST",
              token: authToken,
            });

            updateBatchItem(item.localId, {
              status: "done",
              detail: `${ext.extracted_count} Qs extracted, ${mapped.mappings_created} mapped`,
            });
          } else {
            updateBatchItem(item.localId, {
              status: "done",
              detail: "Uploaded",
            });
          }
        } catch (err) {
          updateBatchItem(item.localId, {
            status: "error",
            detail: err instanceof Error ? err.message : "Upload failed",
          });
        }
      }

      if (lastUploadedId) {
        setReviewPaperId(lastUploadedId);
      }
      setStatusMessage(
        `${syllabusNote}Processed ${uploadedCount} paper(s) for ${normalizedCode}. Review extracted questions before publishing.`
      );
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Batch upload failed.");
    } finally {
      setUploadingPyq(false);
    }
  }

  async function handleExtractPaper(paperId: string) {
    clearAlerts();
    try {
      const res = await apiFetch<{
        extracted_count: number;
        ocr_pages: number;
        page_count: number;
      }>(`/api/admin/papers/${paperId}/extract?force=true`, {
        method: "POST",
        token: authToken,
      });
      setStatusMessage(
        `Extracted ${res.extracted_count} question(s) across ${res.page_count} page(s) (${res.ocr_pages} via OCR).`
      );
      setReviewPaperId(paperId);
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Extraction failed."
      );
    }
  }

  async function handleAutoMapPaper(paperId: string) {
    clearAlerts();
    try {
      const res = await apiFetch<{
        mappings_created: number;
        flagged_for_review: number;
        similarity_links_created: number;
      }>(`/api/admin/papers/${paperId}/auto-map`, {
        method: "POST",
        token: authToken,
      });
      setStatusMessage(
        `Created ${res.mappings_created} syllabus mapping(s) (${res.flagged_for_review} flagged for review) and ${res.similarity_links_created} similarity link(s).`
      );
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Auto-mapping failed."
      );
    }
  }

  async function handleTogglePublishPaper(paper: ApiPaper) {
    clearAlerts();
    try {
      await apiFetch(
        `/api/admin/papers/${paper.id}/publish?is_published=${!paper.is_published}`,
        { method: "PATCH", token: authToken }
      );
      setStatusMessage(
        !paper.is_published
          ? `Published ${paper.subject_code} (${paper.exam_year}).`
          : `Unpublished ${paper.subject_code} (${paper.exam_year}).`
      );
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Action failed.");
    }
  }

  async function handleAddBranch(e: FormEvent) {
    e.preventDefault();
    clearAlerts();
    try {
      await apiFetch("/api/admin/branches", {
        method: "POST",
        body: JSON.stringify({ code: newBranchCode, name: newBranchName }),
        token: authToken,
      });
      setNewBranchCode("");
      setNewBranchName("");
      setStatusMessage("Added branch.");
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not add branch."
      );
    }
  }

  async function handleCreateSubject(e: FormEvent) {
    e.preventDefault();
    clearAlerts();
    try {
      const created = await apiFetch<ApiSubject>("/api/admin/subjects", {
        method: "POST",
        body: JSON.stringify({
          official_code: newSubjCode,
          official_name: newSubjName,
          offerings: newOfferings.map((o) => ({
            branch_code: o.branch_code,
            semester_number: Number(o.semester_number),
            offering_code: o.offering_code.trim() || null,
          })),
        }),
        token: authToken,
      });
      setNewSubjCode("");
      setNewSubjName("");
      setSyllabusSubjectCode(created.official_code);
      setStatusMessage(`Created subject ${created.official_code}.`);
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not create subject."
      );
    }
  }

  async function handleUploadSyllabusFiles(e: FormEvent) {
    e.preventDefault();
    clearAlerts();
    if (!syllabusSubjectCode) {
      setErrorMessage("Select a subject first.");
      return;
    }
    const filesToUpload =
      syllabusFiles.length > 0
        ? syllabusFiles
        : Array.from(syllabusInputRef.current?.files ?? []);
    if (filesToUpload.length === 0) {
      setErrorMessage("Choose a syllabus PDF or screenshot image first.");
      return;
    }
    setUploadingSyllabus(true);
    try {
      const created = await uploadSyllabusFileBatch(
        syllabusSubjectCode,
        filesToUpload,
        syllabusVersionLabel,
        syllabusEffectiveYear
      );
      setSyllabusFiles([]);
      if (syllabusInputRef.current) {
        syllabusInputRef.current.value = "";
      }
      setSelectedSubjectSyllabi((prev) => [created, ...prev]);
      setStatusMessage(
        `Extracted syllabus for ${syllabusSubjectCode} (${created.topics.length} modules). Review or edit below.`
      );
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Syllabus upload failed."
      );
    } finally {
      setUploadingSyllabus(false);
    }
  }

  async function handleCreateSyllabusFromText(e: FormEvent) {
    e.preventDefault();
    clearAlerts();
    if (!syllabusSubjectCode) {
      setErrorMessage("Select a subject first.");
      return;
    }
    if (!syllabusText.trim()) {
      setErrorMessage("Paste syllabus modules or text first.");
      return;
    }

    try {
      const created = await apiFetch<ApiSyllabusVersion>(
        `/api/admin/subjects/${encodeURIComponent(syllabusSubjectCode)}/syllabi`,
        {
          method: "POST",
          body: JSON.stringify({
            version_label: syllabusVersionLabel.trim() || "MAKAUT R23",
            effective_year: syllabusEffectiveYear.trim()
              ? Number(syllabusEffectiveYear)
              : null,
            is_active: true,
            raw_text: syllabusText,
          }),
          token: authToken,
        }
      );
      setSelectedSubjectSyllabi((prev) => [created, ...prev]);
      setStatusMessage(
        `Saved ${created.topics.length} syllabus modules for ${syllabusSubjectCode}.`
      );
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not save syllabus."
      );
    }
  }

  async function handleExtractWholeSemester(e: FormEvent) {
    e.preventDefault();
    clearAlerts();
    const filesToUpload =
      semesterFiles.length > 0
        ? semesterFiles
        : Array.from(semesterInputRef.current?.files ?? []);
    if (filesToUpload.length === 0) {
      setErrorMessage("Select a whole-semester syllabus PDF or screenshot(s).");
      return;
    }

    const allPdf = filesToUpload.every(isPdfFile);
    const allImg = filesToUpload.every(isImageFile);
    if (!allPdf && !allImg) {
      setErrorMessage("Upload either 1 PDF OR screenshot images — do not mix file types.");
      return;
    }
    if (allPdf && filesToUpload.length > 1) {
      setErrorMessage("Upload a single whole-semester PDF at a time.");
      return;
    }
    const sizeErr = validateUploadByteSize(filesToUpload, { cumulative: allImg });
    if (sizeErr) {
      setErrorMessage(sizeErr);
      return;
    }

    setExtractingSemester(true);
    try {
      const form = new FormData();
      for (const f of filesToUpload) {
        form.append("files", f);
      }
      form.append("branch_code", semesterBranch);
      form.append("semester_number", semesterNumber);
      form.append("version_label", semesterVersionLabel.trim() || "MAKAUT R23");
      if (semesterEffectiveYear.trim()) {
        form.append("effective_year", semesterEffectiveYear.trim());
      }

      const extracted = await apiFetch<ApiSemesterSyllabusExtractionResponse>(
        "/api/admin/syllabi/extract-semester",
        { method: "POST", body: form, token: authToken }
      );
      setSemesterFiles([]);
      if (semesterInputRef.current) {
        semesterInputRef.current.value = "";
      }
      setSemesterExtractionMeta({
        storageKey: extracted.source_pdf_storage_key,
        pageCount: extracted.page_count,
        classification: extracted.document_classification,
        branchCode: extracted.branch_code,
        semesterNum: extracted.semester_number,
        versionLabel: extracted.version_label,
        effectiveYear: extracted.effective_year,
      });
      setSemesterDrafts(
        extracted.subjects.map((subj) => ({ ...subj, selected: true }))
      );
      setStatusMessage(
        `Detected ${extracted.subjects.length} subject(s) across ${extracted.page_count} page(s). Review & approve below before saving.`
      );
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Whole-semester extraction failed."
      );
    } finally {
      setExtractingSemester(false);
    }
  }

  async function handleApproveWholeSemester() {
    clearAlerts();
    if (!semesterExtractionMeta) return;
    const selected = semesterDrafts.filter((s) => s.selected);
    if (selected.length === 0) {
      setErrorMessage("Select at least one extracted subject to approve.");
      return;
    }

    setApprovingSemester(true);
    try {
      const resp = await apiFetch<ApiSemesterSyllabusApproveResponse>(
        "/api/admin/syllabi/approve-semester",
        {
          method: "POST",
          body: JSON.stringify({
            branch_code: semesterExtractionMeta.branchCode,
            semester_number: semesterExtractionMeta.semesterNum,
            version_label: semesterExtractionMeta.versionLabel,
            effective_year: semesterExtractionMeta.effectiveYear,
            is_active: true,
            source_pdf_storage_key: semesterExtractionMeta.storageKey,
            subjects: selected.map((s) => ({
              subject_code: s.subject_code,
              subject_name: s.subject_name,
              offering_code: s.offering_code?.trim() || null,
              needs_review: s.warnings.length > 0,
              modules: s.modules.map((m) => ({
                module_number: m.module_number,
                title: m.title,
                description: m.description || null,
              })),
            })),
          }),
          token: authToken,
        }
      );
      setSemesterExtractionMeta(null);
      setSemesterDrafts([]);
      setStatusMessage(
        `Approved and saved ${resp.approved_count} subject syllabus(es) for ${semesterExtractionMeta.branchCode} Sem ${semesterExtractionMeta.semesterNum}.`
      );
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not approve semester syllabus."
      );
    } finally {
      setApprovingSemester(false);
    }
  }

  async function handleDiscardWholeSemester() {
    clearAlerts();
    if (semesterExtractionMeta?.storageKey) {
      try {
        await apiFetch(
          `/api/admin/syllabi/draft-file?storage_key=${encodeURIComponent(semesterExtractionMeta.storageKey)}`,
          { method: "DELETE", token: authToken }
        );
      } catch {
        // Ignore cleanup failure when dismissing preview
      }
    }
    setSemesterExtractionMeta(null);
    setSemesterDrafts([]);
  }

  async function handleSaveQuestion(q: ApiExtractedQuestion) {
    clearAlerts();
    try {
      const updated = await apiFetch<ApiExtractedQuestion>(
        `/api/admin/questions/${q.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            question_number: q.question_number,
            marks: q.marks,
            page_number: q.page_number,
            question_text: q.question_text,
            review_status: q.review_status,
            is_published: q.is_published,
          }),
          token: authToken,
        }
      );
      setReviewQuestions((prev) =>
        prev.map((item) => (item.id === updated.id ? updated : item))
      );
      setStatusMessage(`Saved ${updated.question_number}.`);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not update question."
      );
    }
  }

  async function handleVerifyAndPublishAllQuestions() {
    clearAlerts();
    if (visibleReviewQuestions.length === 0) return;
    try {
      const updatedList = await Promise.all(
        visibleReviewQuestions.map((q) =>
          apiFetch<ApiExtractedQuestion>(`/api/admin/questions/${q.id}`, {
            method: "PATCH",
            body: JSON.stringify({
              question_number: q.question_number,
              marks: q.marks,
              page_number: q.page_number,
              question_text: q.question_text,
              review_status: "verified",
              is_published: true,
            }),
            token: authToken,
          })
        )
      );
      setReviewQuestions(updatedList);
      setStatusMessage(
        `Verified and published all ${updatedList.length} extracted question(s) for this paper.`
      );
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Bulk verify failed."
      );
    }
  }

  async function handleApproveMapping(id: string) {
    clearAlerts();
    try {
      await apiFetch(`/api/admin/mappings/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ needs_review: false, match_type: "verified_exact" }),
        token: authToken,
      });
      setMappingReviews((prev) => prev.filter((m) => m.id !== id));
      setStatusMessage("Approved syllabus mapping.");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Approval failed.");
    }
  }

  async function handleDeleteMapping(id: string) {
    clearAlerts();
    try {
      await apiFetch(`/api/admin/mappings/${id}`, {
        method: "DELETE",
        token: authToken,
      });
      setMappingReviews((prev) => prev.filter((m) => m.id !== id));
      setStatusMessage("Removed mapping.");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Delete failed.");
    }
  }

  async function handleConfirmSimilarity(
    id: string,
    similarityType: "identical" | "conceptually_similar"
  ) {
    clearAlerts();
    try {
      await apiFetch(`/api/admin/similarity/${id}`, {
        method: "PATCH",
        body: JSON.stringify({
          similarity_type: similarityType,
          is_confirmed: true,
        }),
        token: authToken,
      });
      setSimilarityReviews((prev) => prev.filter((s) => s.id !== id));
      setStatusMessage(`Confirmed link as ${similarityType}.`);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Failed.");
    }
  }

  async function handleDeleteSyllabus(syllabusId: string, label: string) {
    clearAlerts();
    try {
      await apiFetch(`/api/admin/syllabi/${syllabusId}`, {
        method: "DELETE",
        token: authToken,
      });
      setSelectedSubjectSyllabi((prev) => prev.filter((s) => s.id !== syllabusId));
      setInlineSubjectSyllabi((prev) => prev.filter((s) => s.id !== syllabusId));
      setStatusMessage(`Deleted syllabus "${label}".`);
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not delete syllabus."
      );
    }
  }

  async function handleVerifyAnswer(
    answerId: string,
    statusVal: "admin_reviewed" | "verified"
  ) {
    clearAlerts();
    try {
      await apiFetch(`/api/admin/answers/${answerId}`, {
        method: "PATCH",
        body: JSON.stringify({ verification_status: statusVal }),
        token: authToken,
      });
      setStatusMessage(`Updated answer status to ${statusVal}.`);
      await loadDashboardData(authToken);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "Update failed.");
    }
  }

  if (!authChecked) {
    return (
      <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-12">
        <div className="h-40 max-w-md mx-auto bg-surface-container-lowest border border-outline-variant rounded-xl animate-pulse" />
      </main>
    );
  }

  if (!adminUser) {
    return (
      <main className="flex-1 w-full max-w-[1200px] mx-auto px-4 sm:px-6 py-12 flex items-center justify-center">
        <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-8 max-w-md w-full space-y-5">
          <div className="space-y-1">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-lg bg-primary-fixed text-on-primary-fixed-variant text-label-sm">
              <ShieldCheck className="w-3.5 h-3.5" aria-hidden="true" />
              Authorised Access Only
            </span>
            <h1 className="text-headline-md text-on-surface pt-1">
              Admin Dashboard Sign In
            </h1>
            <p className="text-body-sm text-on-surface-variant">
              Student browsing remains open without login. Sign in to upload papers, manage syllabi, and review extracted content.
            </p>
          </div>

          {loginError && (
            <div className="p-3 rounded-lg bg-error-container text-on-error-container text-body-sm">
              {loginError}
            </div>
          )}

          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label
                htmlFor="admin-email"
                className="block text-label-sm text-on-surface-variant mb-1"
              >
                Admin Email
              </label>
              <input
                id="admin-email"
                type="email"
                required
                value={loginEmail}
                onChange={(e) => setLoginEmail(e.target.value)}
                placeholder="admin@vidyapeethh.in"
                className="w-full h-10 px-3 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-md text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
              />
            </div>

            <div>
              <label
                htmlFor="admin-password"
                className="block text-label-sm text-on-surface-variant mb-1"
              >
                Password
              </label>
              <input
                id="admin-password"
                type="password"
                required
                value={loginPassword}
                onChange={(e) => setLoginPassword(e.target.value)}
                className="w-full h-10 px-3 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-md text-on-surface focus:outline-none focus:border-primary-container focus:ring-1 focus:ring-primary-container"
              />
            </div>

            <button
              type="submit"
              disabled={loginSubmitting}
              className="w-full h-10 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors disabled:opacity-60"
            >
              {loginSubmitting ? "Signing in..." : "Sign In to Admin"}
            </button>
          </form>
        </div>
      </main>
    );
  }

  return (
    <main className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-5 border-b border-outline-variant">
        <div>
          <span className="text-label-sm text-on-secondary-container bg-secondary-container px-2 py-0.5 rounded-lg">
            Stage 1 Admin Workspace
          </span>
          <h1 className="text-headline-md text-on-surface mt-1">
            Vidyapeethh Academic &amp; Content Dashboard
          </h1>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => loadDashboardData(authToken)}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-surface-container-lowest border border-outline-variant text-label-md text-on-surface-variant hover:text-on-surface"
          >
            <RefreshCw className="w-4 h-4" aria-hidden="true" />
            Refresh
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-surface-container-lowest border border-outline-variant text-label-md text-on-surface-variant hover:text-error"
          >
            <LogOut className="w-4 h-4" aria-hidden="true" />
            Sign Out
          </button>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div
        role="tablist"
        aria-label="Admin Sections"
        className="inline-flex flex-wrap gap-1 p-1 bg-surface-container-low border border-outline-variant rounded-xl"
      >
        {(
          [
            { id: "papers", label: "PYQ Upload & Papers", icon: FileUp },
            { id: "subjects", label: "Subjects & Syllabi", icon: BookOpen },
            {
              id: "review",
              label: `Review Queue (${mappingReviews.length + similarityReviews.length + answerReviews.length})`,
              icon: ClipboardCheck,
            },
            { id: "analytics", label: "Private Analytics", icon: BarChart3 },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(tab.id)}
              className={
                active
                  ? "inline-flex items-center gap-2 px-4 py-2 rounded-lg text-label-md bg-surface-container-lowest text-primary border border-outline-variant"
                  : "inline-flex items-center gap-2 px-4 py-2 rounded-lg text-label-md text-on-surface-variant hover:text-on-surface"
              }
            >
              <Icon className="w-4 h-4" aria-hidden="true" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {statusMessage && (
        <div className="p-3.5 rounded-xl bg-primary-fixed/60 border border-primary/20 text-primary text-body-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" aria-hidden="true" />
          <span>{statusMessage}</span>
        </div>
      )}

      {errorMessage && (
        <div className="p-3.5 rounded-xl bg-error-container text-on-error-container text-body-sm">
          {errorMessage}
        </div>
      )}

      {/* TAB 1: Fast Multi-Year PYQ + Inline Syllabus Upload */}
      {activeTab === "papers" && (
        <div className="space-y-6">
          <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
              <div>
                <h2 className="text-headline-sm text-on-surface">
                  Upload Question Papers &amp; Optional Syllabus
                </h2>
              </div>
              <div className="flex items-center gap-2 self-start sm:self-auto">
                {matchedSubjectRecord && (
                  <span className="px-2.5 py-1 rounded-lg bg-primary-fixed/60 text-primary text-label-sm">
                    Registered Subject: {matchedSubjectRecord.official_code}
                  </span>
                )}
                <button
                  type="button"
                  onClick={() => toggleSection("upload-pyq")}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-container-low border border-outline-variant text-label-sm text-on-surface-variant hover:text-primary"
                >
                  {collapsedSections["upload-pyq"] ? (
                    <>
                      <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Maximize</span>
                    </>
                  ) : (
                    <>
                      <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Minimize</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {!collapsedSections["upload-pyq"] && (
              <form onSubmit={handleUploadBatchAndSyllabus} className="space-y-5">
              {/* Subject & Offering Row */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                <div>
                  <label className="block text-label-sm text-on-surface-variant mb-1">
                    Existing Subject (Quick Fill)
                  </label>
                  <select
                    value={selectedExistingSubject}
                    onChange={(e) => handleSelectExistingSubject(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm"
                  >
                    <option value="">-- New or Custom --</option>
                    {subjects.map((s) => (
                      <option key={s.id} value={s.official_code}>
                        {s.official_code} — {s.official_name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-label-sm text-on-surface-variant mb-1">
                    Subject Code
                  </label>
                  <input
                    type="text"
                    required
                    value={pyqSubjectCode}
                    onChange={(e) => {
                      setSelectedExistingSubject("");
                      setPyqSubjectCode(e.target.value);
                    }}
                    placeholder="PCC-CS701"
                    className="w-full h-9 px-3 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm"
                  />
                </div>

                <div>
                  <label className="block text-label-sm text-on-surface-variant mb-1">
                    Subject Name
                  </label>
                  <input
                    type="text"
                    required
                    value={pyqSubjectName}
                    onChange={(e) => setPyqSubjectName(e.target.value)}
                    placeholder="Machine Learning"
                    className="w-full h-9 px-3 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm"
                  />
                </div>

                <div>
                  <label className="block text-label-sm text-on-surface-variant mb-1">
                    Original Branch
                  </label>
                  <select
                    value={pyqBranch}
                    onChange={(e) => setPyqBranch(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm"
                  >
                    {branches.map((b) => (
                      <option key={b.id} value={b.code}>
                        {b.code} — {b.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-label-sm text-on-surface-variant mb-1">
                    Original Semester
                  </label>
                  <select
                    value={pyqSemester}
                    onChange={(e) => setPyqSemester(e.target.value)}
                    className="w-full h-9 px-2.5 bg-surface-container-lowest border border-outline-variant rounded-xl text-body-sm"
                  >
                    {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
                      <option key={s} value={String(s)}>
                        Semester {s}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Multi-Year PDF Picker */}
              <div className="p-4 rounded-xl bg-surface-container-low/50 border border-outline-variant space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div>
                    <label className="block text-label-md text-on-surface">
                      Select 1 or More PYQ PDFs (e.g., 2021, 2022, 2023)
                    </label>
                    <p className="text-body-sm text-on-surface-variant">
                      Years in filenames (e.g. `ML_2022.pdf`) are auto-detected for you to confirm below.
                    </p>
                  </div>
                  <input
                    type="file"
                    multiple
                    accept="application/pdf,.pdf"
                    onChange={(e) => {
                      handleAddFilesToBatch(e.target.files);
                      e.target.value = "";
                    }}
                    className="text-body-sm text-on-surface file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border file:border-outline-variant file:bg-surface-container-lowest file:text-primary file:text-label-md"
                  />
                </div>

                {batchQueue.length > 0 && (
                  <div className="bg-surface-container-lowest border border-outline-variant rounded-xl divide-y divide-outline-variant">
                    {batchQueue.map((item) => (
                      <div
                        key={item.localId}
                        className="p-3 grid grid-cols-1 md:grid-cols-12 gap-2 items-center text-body-sm"
                      >
                        <div className="md:col-span-4 truncate">
                          <p className="font-medium text-on-surface truncate">
                            {item.file.name}
                          </p>
                          {item.detail && (
                            <p
                              className={
                                item.status === "error"
                                  ? "text-label-sm text-error"
                                  : "text-label-sm text-primary"
                              }
                            >
                              {item.detail}
                            </p>
                          )}
                        </div>

                        <div className="md:col-span-2">
                          <input
                            type="number"
                            min={1995}
                            max={2100}
                            value={item.examYear}
                            onChange={(e) =>
                              updateBatchItem(item.localId, {
                                examYear: e.target.value,
                              })
                            }
                            aria-label="Exam Year"
                            className="w-full h-8 px-2 border border-outline-variant rounded-lg text-body-sm tabular-nums"
                          />
                        </div>

                        <div className="md:col-span-2">
                          <input
                            type="text"
                            value={item.examType}
                            onChange={(e) =>
                              updateBatchItem(item.localId, {
                                examType: e.target.value,
                              })
                            }
                            placeholder="End Sem"
                            aria-label="Exam Type"
                            className="w-full h-8 px-2 border border-outline-variant rounded-lg text-body-sm"
                          />
                        </div>

                        <div className="md:col-span-2">
                          <input
                            type="text"
                            value={item.session}
                            onChange={(e) =>
                              updateBatchItem(item.localId, {
                                session: e.target.value,
                              })
                            }
                            placeholder="Session (opt)"
                            aria-label="Session"
                            className="w-full h-8 px-2 border border-outline-variant rounded-lg text-body-sm"
                          />
                        </div>

                        <div className="md:col-span-1">
                          <input
                            type="number"
                            value={item.fullMarks}
                            onChange={(e) =>
                              updateBatchItem(item.localId, {
                                fullMarks: e.target.value,
                              })
                            }
                            placeholder="70"
                            aria-label="Full Marks"
                            className="w-full h-8 px-2 border border-outline-variant rounded-lg text-body-sm tabular-nums"
                          />
                        </div>

                        <div className="md:col-span-1 flex justify-end">
                          <button
                            type="button"
                            onClick={() => removeBatchItem(item.localId)}
                            className="p-1.5 rounded-lg text-on-surface-variant hover:text-error"
                            aria-label="Remove file"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Inline Optional Syllabus Attachment */}
              <div className="p-4 rounded-xl border border-outline-variant space-y-3">
                <label className="inline-flex items-center gap-2 text-label-md text-on-surface cursor-pointer">
                  <input
                    type="checkbox"
                    checked={includeInlineSyllabus}
                    onChange={(e) => setIncludeInlineSyllabus(e.target.checked)}
                  />
                  <span>Also upload / attach syllabus for this subject right here</span>
                </label>

                {includeInlineSyllabus && (
                  <div className="pt-2 space-y-3 border-t border-outline-variant/60">
                    <div className="flex flex-wrap items-center gap-3">
                      <input
                        type="text"
                        value={inlineSyllabusVersion}
                        onChange={(e) => setInlineSyllabusVersion(e.target.value)}
                        placeholder="Syllabus Version (e.g. MAKAUT R23)"
                        className="h-9 px-3 border border-outline-variant rounded-xl text-body-sm"
                      />
                      <div className="inline-flex p-0.5 bg-surface-container-low border border-outline-variant rounded-lg">
                        <button
                          type="button"
                          onClick={() => setInlineSyllabusMode("file")}
                          className={
                            inlineSyllabusMode === "file"
                              ? "px-3 py-1 rounded text-label-sm bg-surface-container-lowest text-primary"
                              : "px-3 py-1 rounded text-label-sm text-on-surface-variant"
                          }
                        >
                          PDF / Screenshot(s)
                        </button>
                        <button
                          type="button"
                          onClick={() => setInlineSyllabusMode("text")}
                          className={
                            inlineSyllabusMode === "text"
                              ? "px-3 py-1 rounded text-label-sm bg-surface-container-lowest text-primary"
                              : "px-3 py-1 rounded text-label-sm text-on-surface-variant"
                          }
                        >
                          Paste Modules
                        </button>
                      </div>
                    </div>

                    {inlineSyllabusMode === "file" ? (
                      <div className="space-y-1.5">
                        <input
                          ref={inlineSyllabusInputRef}
                          type="file"
                          multiple
                          accept={ACCEPTED_SYLLABUS_TYPES}
                          onChange={(e) =>
                            setInlineSyllabusFiles(
                              Array.from(e.target.files ?? [])
                            )
                          }
                          className="text-body-sm"
                        />
                        <p className="text-label-sm text-on-surface-variant">
                          {inlineSyllabusFiles.length > 0
                            ? `${inlineSyllabusFiles.length} file(s) selected: ${inlineSyllabusFiles.map((f) => f.name).join(", ")}`
                            : "Upload a syllabus PDF or 1+ screenshots (.png, .jpg, .webp) — text and modules will be extracted via OCR."}
                        </p>
                      </div>
                    ) : (
                      <textarea
                        rows={3}
                        value={inlineSyllabusText}
                        onChange={(e) => setInlineSyllabusText(e.target.value)}
                        placeholder={
                          "Module 1: Supervised Learning | linear regression, bias variance\nModule 2: Decision Trees | ID3, entropy"
                        }
                        className="w-full p-2.5 border border-outline-variant rounded-xl text-body-sm"
                      />
                    )}
                  </div>
                )}

                {visibleInlineSyllabi.length > 0 && (
                  <div className="pt-3 border-t border-outline-variant/60 space-y-2">
                    <p className="text-label-sm text-on-surface-variant">
                      Uploaded Syllabi for {matchedSubjectRecord?.official_code}:
                    </p>
                    <div className="space-y-2">
                      {visibleInlineSyllabi.map((sv) => {
                        const isMax = Boolean(expandedSyllabusIds[sv.id]);
                        const sortedTopics = [...sv.topics].sort(
                          (a, b) => a.module_number - b.module_number
                        );
                        return (
                          <div
                            key={sv.id}
                            className="p-3 rounded-lg bg-surface-container-low/50 border border-outline-variant text-body-sm space-y-2"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-medium text-on-surface">
                                {sv.version_label} ({sv.topics.length} modules)
                              </span>
                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => toggleSyllabusExpand(sv.id)}
                                  className="inline-flex items-center gap-1 px-2 py-1 rounded bg-surface-container-lowest border border-outline-variant text-label-sm text-primary hover:bg-primary-fixed/40"
                                >
                                  {isMax ? (
                                    <>
                                      <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                                      <span>Minimize</span>
                                    </>
                                  ) : (
                                    <>
                                      <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                                      <span>Maximize &amp; Edit</span>
                                    </>
                                  )}
                                </button>
                                <button
                                  type="button"
                                  onClick={() =>
                                    handleDeleteSyllabus(sv.id, sv.version_label)
                                  }
                                  className="inline-flex items-center gap-1 px-2 py-1 rounded border border-outline-variant text-label-sm text-error hover:bg-error-container/40"
                                  aria-label={`Delete syllabus ${sv.version_label}`}
                                >
                                  <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                                  <span>Delete</span>
                                </button>
                              </div>
                            </div>

                            {isMax && (
                              <div className="pt-2 border-t border-outline-variant/60 space-y-2">
                                {sortedTopics.map((topic) =>
                                  editingTopicId === topic.id ? (
                                    <div
                                      key={topic.id}
                                      className="p-3 rounded-lg bg-surface-container-lowest border border-outline-variant space-y-2"
                                    >
                                      <input
                                        type="text"
                                        value={editingTopicTitle}
                                        onChange={(e) =>
                                          setEditingTopicTitle(e.target.value)
                                        }
                                        className="w-full h-8 px-2.5 border border-outline-variant rounded-lg text-body-sm"
                                      />
                                      <textarea
                                        rows={3}
                                        value={editingTopicDesc}
                                        onChange={(e) =>
                                          setEditingTopicDesc(e.target.value)
                                        }
                                        placeholder="Module topics / description"
                                        className="w-full p-2 border border-outline-variant rounded-lg text-body-sm"
                                      />
                                      <div className="flex items-center gap-2">
                                        <button
                                          type="button"
                                          onClick={() =>
                                            handleSaveSyllabusTopic(sv.id, topic.id)
                                          }
                                          className="px-3 py-1 rounded-lg bg-primary-container text-on-primary text-label-sm"
                                        >
                                          Save
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() => setEditingTopicId(null)}
                                          className="px-3 py-1 rounded-lg border border-outline-variant text-label-sm"
                                        >
                                          Cancel
                                        </button>
                                      </div>
                                    </div>
                                  ) : (
                                    <div
                                      key={topic.id}
                                      className="p-2.5 rounded-lg bg-surface-container-lowest border border-outline-variant/80 flex items-start justify-between gap-2"
                                    >
                                      <div className="space-y-0.5">
                                        <p className="font-medium text-on-surface">
                                          {topic.title}
                                        </p>
                                        {topic.description && (
                                          <p className="text-on-surface-variant whitespace-pre-wrap">
                                            {topic.description}
                                          </p>
                                        )}
                                      </div>
                                      <button
                                        type="button"
                                        onClick={() => startEditingTopic(topic)}
                                        className="px-2 py-1 rounded border border-outline-variant text-label-sm text-primary hover:bg-surface-container-low shrink-0"
                                      >
                                        Edit
                                      </button>
                                    </div>
                                  )
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* Pipeline Options + Submit */}
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex flex-wrap items-center gap-5 text-body-sm text-on-surface-variant">
                  {!matchedSubjectRecord && (
                    <label className="inline-flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={autoCreateSubject}
                        onChange={(e) => setAutoCreateSubject(e.target.checked)}
                      />
                      <span>Auto-register subject &amp; offering if new</span>
                    </label>
                  )}
                  <label className="inline-flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoExtractAndMap}
                      onChange={(e) => setAutoExtractAndMap(e.target.checked)}
                    />
                    <span>Automatically extract questions &amp; map to syllabus</span>
                  </label>
                </div>

                <div className="flex items-center gap-2">
                  {batchQueue.some((i) => i.status === "done") && (
                    <button
                      type="button"
                      onClick={() =>
                        setBatchQueue((prev) =>
                          prev.filter((i) => i.status !== "done")
                        )
                      }
                      className="px-3 h-9 rounded-xl border border-outline-variant text-label-md text-on-surface-variant hover:text-on-surface"
                    >
                      Clear Completed
                    </button>
                  )}
                  <button
                    type="submit"
                    disabled={uploadingPyq}
                    className="inline-flex items-center gap-2 px-5 h-10 rounded-xl bg-primary-container text-on-primary text-label-lg hover:bg-primary transition-colors disabled:opacity-60"
                  >
                    <FileUp className="w-4 h-4" aria-hidden="true" />
                    <span>
                      {uploadingPyq
                        ? "Processing..."
                        : batchQueue.length > 1
                          ? `Upload & Process (${batchQueue.length} Papers)`
                          : "Upload & Process"}
                    </span>
                  </button>
                </div>
              </div>
            </form>
            )}
          </section>

          <section className="bg-surface-container-lowest border border-outline-variant rounded-xl overflow-hidden">
            <div className="p-4 border-b border-outline-variant flex items-center justify-between gap-2">
              <h2 className="text-headline-sm text-on-surface">
                Uploaded Papers ({papers.length})
              </h2>
              <button
                type="button"
                onClick={() => toggleSection("uploaded-papers")}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-container-low border border-outline-variant text-label-sm text-on-surface-variant hover:text-primary"
              >
                {collapsedSections["uploaded-papers"] ? (
                  <>
                    <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Maximize</span>
                  </>
                ) : (
                  <>
                    <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Minimize</span>
                  </>
                )}
              </button>
            </div>

            {!collapsedSections["uploaded-papers"] && (
              papers.length === 0 ? (
              <p className="p-6 text-body-sm text-on-surface-variant">
                No question papers uploaded yet.
              </p>
            ) : (
              <div className="divide-y divide-outline-variant">
                {papers.map((paper) => (
                  <div
                    key={paper.id}
                    className="p-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-primary-fixed text-on-primary-fixed-variant text-label-sm tabular-nums">
                          {paper.subject_code}
                        </span>
                        <span className="text-label-lg text-on-surface">
                          {paper.subject_name}
                        </span>
                        <span className="px-2 py-0.5 rounded bg-surface-container-low text-on-surface-variant text-label-sm">
                          {paper.extraction_status}
                        </span>
                        <span
                          className={
                            paper.is_published
                              ? "px-2 py-0.5 rounded bg-primary-fixed/60 text-primary text-label-sm"
                              : "px-2 py-0.5 rounded bg-surface-container text-on-surface-variant text-label-sm"
                          }
                        >
                          {paper.is_published ? "Published" : "Draft"}
                        </span>
                      </div>
                      <p className="text-body-sm text-on-surface-variant tabular-nums">
                        {paper.branch_code} · Sem {paper.semester_number} ·{" "}
                        {paper.exam_type} {paper.exam_year} ·{" "}
                        {paper.original_filename}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleExtractPaper(paper.id)}
                        className="px-3 py-1.5 rounded-lg bg-surface-container-low border border-outline-variant text-label-md text-primary hover:bg-primary-fixed/50"
                      >
                        Extract Questions
                      </button>
                      <button
                        type="button"
                        onClick={() => handleAutoMapPaper(paper.id)}
                        className="px-3 py-1.5 rounded-lg bg-surface-container-low border border-outline-variant text-label-md text-on-surface hover:border-outline"
                      >
                        Auto-Map Topics
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setReviewPaperId(paper.id);
                          setActiveTab("review");
                        }}
                        className="px-3 py-1.5 rounded-lg bg-surface-container-lowest border border-outline-variant text-label-md text-on-surface-variant hover:text-on-surface"
                      >
                        Review Questions
                      </button>
                      <button
                        type="button"
                        onClick={() => handleTogglePublishPaper(paper)}
                        className={
                          paper.is_published
                            ? "px-3 py-1.5 rounded-lg bg-surface-container border border-outline-variant text-label-md text-on-surface"
                            : "px-3 py-1.5 rounded-lg bg-primary-container text-on-primary text-label-md hover:bg-primary"
                        }
                      >
                        {paper.is_published ? "Unpublish" : "Publish"}
                      </button>
                      <Link
                        href={`/papers/${paper.id}`}
                        className="px-3 py-1.5 rounded-lg border border-outline-variant text-label-md text-primary hover:underline"
                      >
                        View
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
              )
            )}
          </section>
        </div>
      )}

      {/* TAB 2: Subjects & Easy Syllabus Upload */}
      {activeTab === "subjects" && (
        <div className="space-y-6">
          {/* Whole-Semester Multi-Subject Syllabus Upload */}
          <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-headline-sm text-on-surface">
                  Whole-Semester Syllabus Upload (Multi-Subject)
                </h2>
                <p className="text-body-sm text-on-surface-variant">
                  Upload a complete semester syllabus PDF or screenshots; Vidyapeethh segments subjects and units for your review before saving.
                </p>
              </div>
              <button
                type="button"
                onClick={() => toggleSection("whole-semester-syllabus")}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-container-low border border-outline-variant text-label-sm text-on-surface-variant hover:text-primary"
              >
                {collapsedSections["whole-semester-syllabus"] ? (
                  <>
                    <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Maximize</span>
                  </>
                ) : (
                  <>
                    <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Minimize</span>
                  </>
                )}
              </button>
            </div>

            {!collapsedSections["whole-semester-syllabus"] && (
              <div className="space-y-5">
                <form
                  onSubmit={handleExtractWholeSemester}
                  className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end p-4 rounded-xl bg-surface-container-low/50 border border-outline-variant"
                >
                  <div>
                    <label className="block text-label-sm text-on-surface-variant mb-1">
                      Branch
                    </label>
                    <select
                      value={semesterBranch}
                      onChange={(e) => setSemesterBranch(e.target.value)}
                      className="w-full h-9 px-2.5 border border-outline-variant rounded-xl text-body-sm bg-surface-container-lowest"
                    >
                      {branches.map((b) => (
                        <option key={b.id} value={b.code}>
                          {b.code} — {b.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-label-sm text-on-surface-variant mb-1">
                      Semester
                    </label>
                    <select
                      value={semesterNumber}
                      onChange={(e) => setSemesterNumber(e.target.value)}
                      className="w-full h-9 px-2.5 border border-outline-variant rounded-xl text-body-sm bg-surface-container-lowest"
                    >
                      {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
                        <option key={n} value={String(n)}>
                          Sem {n}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-label-sm text-on-surface-variant mb-1">
                      Syllabus Version
                    </label>
                    <input
                      type="text"
                      value={semesterVersionLabel}
                      onChange={(e) => setSemesterVersionLabel(e.target.value)}
                      className="w-full h-9 px-3 border border-outline-variant rounded-xl text-body-sm bg-surface-container-lowest"
                    />
                  </div>
                  <div>
                    <label className="block text-label-sm text-on-surface-variant mb-1">
                      Effective Year
                    </label>
                    <input
                      type="number"
                      value={semesterEffectiveYear}
                      onChange={(e) => setSemesterEffectiveYear(e.target.value)}
                      className="w-full h-9 px-3 border border-outline-variant rounded-xl text-body-sm tabular-nums bg-surface-container-lowest"
                    />
                  </div>
                  <div className="sm:col-span-2 lg:col-span-1">
                    <button
                      type="submit"
                      disabled={extractingSemester}
                      className="w-full h-9 px-3 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary disabled:opacity-60"
                    >
                      {extractingSemester ? "Extracting..." : "Extract Subjects"}
                    </button>
                  </div>
                  <div className="sm:col-span-2 lg:col-span-5">
                    <input
                      ref={semesterInputRef}
                      type="file"
                      multiple
                      accept={ACCEPTED_SYLLABUS_TYPES}
                      onChange={(e) =>
                        setSemesterFiles(Array.from(e.target.files ?? []))
                      }
                      className="text-body-sm"
                    />
                    {semesterFiles.length > 0 && (
                      <p className="text-label-sm text-on-surface-variant mt-1">
                        {semesterFiles.length} file(s) selected:{" "}
                        {semesterFiles.map((f) => f.name).join(", ")}
                      </p>
                    )}
                  </div>
                </form>

                {semesterExtractionMeta && (
                  <div className="space-y-4 p-4 rounded-xl border border-primary/30 bg-surface-container-low/30">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="text-body-sm text-on-surface">
                        <span className="font-semibold">
                          Extracted Preview ({semesterDrafts.length} subjects)
                        </span>{" "}
                        · {semesterExtractionMeta.branchCode} Sem{" "}
                        {semesterExtractionMeta.semesterNum} ·{" "}
                        {semesterExtractionMeta.pageCount} page(s) (
                        {semesterExtractionMeta.classification})
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={handleDiscardWholeSemester}
                          className="h-9 px-3 rounded-xl border border-outline-variant text-label-md text-on-surface-variant hover:text-error"
                        >
                          Discard Draft
                        </button>
                        <button
                          type="button"
                          disabled={approvingSemester}
                          onClick={handleApproveWholeSemester}
                          className="h-9 px-4 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary disabled:opacity-60"
                        >
                          {approvingSemester
                            ? "Saving..."
                            : `Approve & Save (${semesterDrafts.filter((d) => d.selected).length})`}
                        </button>
                      </div>
                    </div>

                    <div className="space-y-4">
                      {semesterDrafts.map((subj, sIdx) => (
                        <div
                          key={`${subj.subject_code}-${sIdx}`}
                          className="p-4 rounded-xl bg-surface-container-lowest border border-outline-variant space-y-3"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <label className="inline-flex items-center gap-2 text-label-md text-on-surface cursor-pointer">
                              <input
                                type="checkbox"
                                checked={subj.selected}
                                onChange={(e) =>
                                  setSemesterDrafts((prev) =>
                                    prev.map((item, i) =>
                                      i === sIdx
                                        ? { ...item, selected: e.target.checked }
                                        : item
                                    )
                                  )
                                }
                              />
                              <span>Include Subject</span>
                            </label>
                            <span className="text-label-sm text-on-surface-variant tabular-nums">
                              Source pages: {subj.source_pages.join(", ")} ·{" "}
                              {subj.modules.length} module(s)
                            </span>
                          </div>

                          {subj.warnings.length > 0 && (
                            <div className="p-2.5 rounded-lg bg-error-container/50 border border-error/30 text-on-error-container text-body-sm space-y-0.5">
                              {subj.warnings.map((w, wIdx) => (
                                <p key={wIdx}>Warning: {w}</p>
                              ))}
                            </div>
                          )}

                          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                            <input
                              type="text"
                              value={subj.subject_code}
                              onChange={(e) =>
                                setSemesterDrafts((prev) =>
                                  prev.map((item, i) =>
                                    i === sIdx
                                      ? { ...item, subject_code: e.target.value }
                                      : item
                                  )
                                )
                              }
                              placeholder="Official Code"
                              className="h-9 px-2.5 border border-outline-variant rounded-lg text-body-sm"
                            />
                            <input
                              type="text"
                              value={subj.subject_name}
                              onChange={(e) =>
                                setSemesterDrafts((prev) =>
                                  prev.map((item, i) =>
                                    i === sIdx
                                      ? { ...item, subject_name: e.target.value }
                                      : item
                                  )
                                )
                              }
                              placeholder="Official Subject Name"
                              className="h-9 px-2.5 border border-outline-variant rounded-lg text-body-sm"
                            />
                            <input
                              type="text"
                              value={subj.offering_code ?? ""}
                              onChange={(e) =>
                                setSemesterDrafts((prev) =>
                                  prev.map((item, i) =>
                                    i === sIdx
                                      ? { ...item, offering_code: e.target.value }
                                      : item
                                  )
                                )
                              }
                              placeholder="Alt offering code (optional)"
                              className="h-9 px-2.5 border border-outline-variant rounded-lg text-body-sm"
                            />
                          </div>

                          <div className="space-y-2">
                            <div className="flex items-center justify-between">
                              <span className="text-label-sm text-on-surface-variant">
                                Units / Modules (flexible count)
                              </span>
                              <button
                                type="button"
                                onClick={() =>
                                  setSemesterDrafts((prev) =>
                                    prev.map((item, i) =>
                                      i === sIdx
                                        ? {
                                            ...item,
                                            modules: [
                                              ...item.modules,
                                              {
                                                module_number:
                                                  item.modules.length + 1,
                                                title: `Module ${item.modules.length + 1}`,
                                                description: "",
                                              },
                                            ],
                                          }
                                        : item
                                    )
                                  )
                                }
                                className="inline-flex items-center gap-1 text-label-sm text-primary hover:underline"
                              >
                                <Plus className="w-3.5 h-3.5" aria-hidden="true" />
                                Add Unit
                              </button>
                            </div>
                            {subj.modules.map((mod, mIdx) => (
                              <div
                                key={mIdx}
                                className="p-2.5 rounded-lg bg-surface-container-low/40 border border-outline-variant space-y-1.5"
                              >
                                <div className="flex items-center gap-2">
                                  <input
                                    type="number"
                                    min={1}
                                    value={mod.module_number}
                                    onChange={(e) =>
                                      setSemesterDrafts((prev) =>
                                        prev.map((item, i) =>
                                          i === sIdx
                                            ? {
                                                ...item,
                                                modules: item.modules.map(
                                                  (m, mi) =>
                                                    mi === mIdx
                                                      ? {
                                                          ...m,
                                                          module_number:
                                                            Number(
                                                              e.target.value
                                                            ) || 1,
                                                        }
                                                      : m
                                                ),
                                              }
                                            : item
                                        )
                                      )
                                    }
                                    className="w-16 h-8 px-2 border border-outline-variant rounded text-body-sm tabular-nums bg-surface-container-lowest"
                                  />
                                  <input
                                    type="text"
                                    value={mod.title}
                                    onChange={(e) =>
                                      setSemesterDrafts((prev) =>
                                        prev.map((item, i) =>
                                          i === sIdx
                                            ? {
                                                ...item,
                                                modules: item.modules.map(
                                                  (m, mi) =>
                                                    mi === mIdx
                                                      ? {
                                                          ...m,
                                                          title: e.target.value,
                                                        }
                                                      : m
                                                ),
                                              }
                                            : item
                                        )
                                      )
                                    }
                                    className="flex-1 h-8 px-2 border border-outline-variant rounded text-body-sm bg-surface-container-lowest"
                                  />
                                  {subj.modules.length > 1 && (
                                    <button
                                      type="button"
                                      onClick={() =>
                                        setSemesterDrafts((prev) =>
                                          prev.map((item, i) =>
                                            i === sIdx
                                              ? {
                                                  ...item,
                                                  modules: item.modules.filter(
                                                    (_, mi) => mi !== mIdx
                                                  ),
                                                }
                                              : item
                                          )
                                        )
                                      }
                                      className="p-1 text-error hover:bg-error-container/40 rounded"
                                      aria-label="Remove unit"
                                    >
                                      <Trash2
                                        className="w-3.5 h-3.5"
                                        aria-hidden="true"
                                      />
                                    </button>
                                  )}
                                </div>
                                <textarea
                                  rows={2}
                                  value={mod.description ?? ""}
                                  onChange={(e) =>
                                    setSemesterDrafts((prev) =>
                                      prev.map((item, i) =>
                                        i === sIdx
                                          ? {
                                              ...item,
                                              modules: item.modules.map(
                                                (m, mi) =>
                                                  mi === mIdx
                                                    ? {
                                                        ...m,
                                                        description:
                                                          e.target.value,
                                                      }
                                                    : m
                                              ),
                                            }
                                          : item
                                      )
                                    )
                                  }
                                  placeholder="Topics & keywords"
                                  className="w-full p-2 border border-outline-variant rounded text-body-sm bg-surface-container-lowest"
                                />
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-5">
            <h2 className="text-headline-sm text-on-surface">
              Create Subject &amp; Offerings
            </h2>
            <form onSubmit={handleCreateSubject} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-label-sm text-on-surface-variant mb-1">
                    Official Subject Code
                  </label>
                  <input
                    type="text"
                    required
                    value={newSubjCode}
                    onChange={(e) => setNewSubjCode(e.target.value)}
                    placeholder="PEC-AI601"
                    className="w-full h-9 px-3 border border-outline-variant rounded-xl text-body-sm"
                  />
                </div>
                <div>
                  <label className="block text-label-sm text-on-surface-variant mb-1">
                    Official Subject Name
                  </label>
                  <input
                    type="text"
                    required
                    value={newSubjName}
                    onChange={(e) => setNewSubjName(e.target.value)}
                    placeholder="Machine Learning"
                    className="w-full h-9 px-3 border border-outline-variant rounded-xl text-body-sm"
                  />
                </div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-label-sm text-on-surface-variant">
                    Branch &amp; Semester Offerings
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setNewOfferings((prev) => [
                        ...prev,
                        {
                          branch_code: branches[0]?.code ?? "CSE",
                          semester_number: 5,
                          offering_code: "",
                        },
                      ])
                    }
                    className="inline-flex items-center gap-1 text-label-md text-primary hover:underline"
                  >
                    <Plus className="w-3.5 h-3.5" aria-hidden="true" />
                    Add Offering
                  </button>
                </div>

                {newOfferings.map((off, idx) => (
                  <div key={idx} className="grid grid-cols-3 gap-2">
                    <select
                      value={off.branch_code}
                      onChange={(e) =>
                        setNewOfferings((prev) =>
                          prev.map((item, i) =>
                            i === idx
                              ? { ...item, branch_code: e.target.value }
                              : item
                          )
                        )
                      }
                      className="h-9 px-2 border border-outline-variant rounded-xl text-body-sm"
                    >
                      {branches.map((b) => (
                        <option key={b.id} value={b.code}>
                          {b.code}
                        </option>
                      ))}
                    </select>
                    <select
                      value={off.semester_number}
                      onChange={(e) =>
                        setNewOfferings((prev) =>
                          prev.map((item, i) =>
                            i === idx
                              ? { ...item, semester_number: Number(e.target.value) }
                              : item
                          )
                        )
                      }
                      className="h-9 px-2 border border-outline-variant rounded-xl text-body-sm"
                    >
                      {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
                        <option key={s} value={s}>
                          Sem {s}
                        </option>
                      ))}
                    </select>
                    <input
                      type="text"
                      value={off.offering_code}
                      onChange={(e) =>
                        setNewOfferings((prev) =>
                          prev.map((item, i) =>
                            i === idx
                              ? { ...item, offering_code: e.target.value }
                              : item
                          )
                        )
                      }
                      placeholder="Alt code (optional)"
                      className="h-9 px-2.5 border border-outline-variant rounded-xl text-body-sm"
                    />
                  </div>
                ))}
              </div>

              <button
                type="submit"
                className="px-4 h-9 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary"
              >
                Save Subject
              </button>
            </form>

            <div className="pt-4 border-t border-outline-variant">
              <h3 className="text-label-md text-on-surface mb-2">
                Add MAKAUT Branch
              </h3>
              <form onSubmit={handleAddBranch} className="flex flex-wrap gap-2">
                <input
                  type="text"
                  required
                  value={newBranchCode}
                  onChange={(e) => setNewBranchCode(e.target.value)}
                  placeholder="Code (e.g. ECE)"
                  className="h-9 px-3 border border-outline-variant rounded-xl text-body-sm w-32"
                />
                <input
                  type="text"
                  required
                  value={newBranchName}
                  onChange={(e) => setNewBranchName(e.target.value)}
                  placeholder="Full branch name"
                  className="h-9 px-3 border border-outline-variant rounded-xl text-body-sm flex-1"
                />
                <button
                  type="submit"
                  className="px-3 h-9 rounded-xl border border-outline-variant text-label-md text-primary hover:bg-surface-container-low"
                >
                  Add
                </button>
              </form>
            </div>
          </section>

          <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-headline-sm text-on-surface">
                Easy Syllabus Upload
              </h2>
              <button
                type="button"
                onClick={() => toggleSection("easy-syllabus")}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-surface-container-low border border-outline-variant text-label-sm text-on-surface-variant hover:text-primary"
              >
                {collapsedSections["easy-syllabus"] ? (
                  <>
                    <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Maximize</span>
                  </>
                ) : (
                  <>
                    <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>Minimize</span>
                  </>
                )}
              </button>
            </div>
            {!collapsedSections["easy-syllabus"] && (
              <>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-label-sm text-on-surface-variant mb-1">
                  Subject
                </label>
                <select
                  value={syllabusSubjectCode}
                  onChange={(e) => setSyllabusSubjectCode(e.target.value)}
                  className="w-full h-9 px-2.5 border border-outline-variant rounded-xl text-body-sm"
                >
                  <option value="">Select subject</option>
                  {subjects.map((s) => (
                    <option key={s.id} value={s.official_code}>
                      {s.official_code} — {s.official_name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-label-sm text-on-surface-variant mb-1">
                  Syllabus Version
                </label>
                <input
                  type="text"
                  value={syllabusVersionLabel}
                  onChange={(e) => setSyllabusVersionLabel(e.target.value)}
                  className="w-full h-9 px-3 border border-outline-variant rounded-xl text-body-sm"
                />
              </div>
              <div>
                <label className="block text-label-sm text-on-surface-variant mb-1">
                  Effective Year
                </label>
                <input
                  type="number"
                  value={syllabusEffectiveYear}
                  onChange={(e) => setSyllabusEffectiveYear(e.target.value)}
                  className="w-full h-9 px-3 border border-outline-variant rounded-xl text-body-sm tabular-nums"
                />
              </div>
            </div>

            <form
              onSubmit={handleUploadSyllabusFiles}
              className="p-3.5 rounded-xl bg-surface-container-low/60 border border-outline-variant space-y-2"
            >
              <label className="block text-label-md text-on-surface">
                Option A: Upload Syllabus PDF or Screenshot(s) (auto-extracts text &amp; splits Module 1..N)
              </label>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  ref={syllabusInputRef}
                  type="file"
                  multiple
                  accept={ACCEPTED_SYLLABUS_TYPES}
                  onChange={(e) =>
                    setSyllabusFiles(Array.from(e.target.files ?? []))
                  }
                  className="text-body-sm flex-1"
                />
                <button
                  type="submit"
                  disabled={uploadingSyllabus}
                  className="px-3 h-9 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary disabled:opacity-60"
                >
                  {uploadingSyllabus ? "Extracting..." : "Upload & Extract"}
                </button>
              </div>
              {syllabusFiles.length > 0 && (
                <p className="text-label-sm text-on-surface-variant">
                  {syllabusFiles.length} file(s) ready:{" "}
                  {syllabusFiles.map((f) => f.name).join(", ")}
                </p>
              )}
            </form>

            <form onSubmit={handleCreateSyllabusFromText} className="space-y-2">
              <label className="block text-label-md text-on-surface">
                Option B: Paste Modules (`Title | Keywords/Description` per line)
              </label>
              <textarea
                rows={4}
                value={syllabusText}
                onChange={(e) => setSyllabusText(e.target.value)}
                className="w-full p-3 border border-outline-variant rounded-xl text-body-sm"
              />
              <button
                type="submit"
                className="px-4 h-9 rounded-xl border border-outline-variant text-label-md text-primary hover:bg-surface-container-low"
              >
                Save Modules from Text
              </button>
            </form>

            {visibleSubjectSyllabi.length > 0 && (
              <div className="pt-3 border-t border-outline-variant space-y-2">
                <h3 className="text-label-md text-on-surface">
                  Saved Syllabi for {syllabusSubjectCode}
                </h3>
                {visibleSubjectSyllabi.map((sv) => {
                  const isMax = Boolean(expandedSyllabusIds[sv.id]);
                  const sortedTopics = [...sv.topics].sort(
                    (a, b) => a.module_number - b.module_number
                  );
                  return (
                    <div
                      key={sv.id}
                      className="p-3 rounded-lg bg-surface-container-low/50 border border-outline-variant text-body-sm space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="font-medium text-on-surface">
                          {sv.version_label} ({sv.topics.length} modules)
                        </p>
                        <div className="flex items-center gap-2">
                          {sv.source_pdf_storage_key && (
                            <button
                              type="button"
                              onClick={() => void handleOpenSyllabusSourcePdf(sv.id)}
                              className="px-2 py-1 rounded border border-outline-variant text-label-sm text-primary hover:bg-primary-fixed/40"
                            >
                              Source PDF
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => toggleSyllabusExpand(sv.id)}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded bg-surface-container-lowest border border-outline-variant text-label-sm text-primary hover:bg-primary-fixed/40"
                          >
                            {isMax ? (
                              <>
                                <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                                <span>Minimize</span>
                              </>
                            ) : (
                              <>
                                <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                                <span>Maximize &amp; Edit</span>
                              </>
                            )}
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              handleDeleteSyllabus(sv.id, sv.version_label)
                            }
                            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-outline-variant text-label-sm text-error hover:bg-error-container/40"
                          >
                            <Trash2 className="w-3.5 h-3.5" aria-hidden="true" />
                            Delete
                          </button>
                        </div>
                      </div>
                      {isMax ? (
                        <div className="pt-2 border-t border-outline-variant/60 space-y-2">
                          {sortedTopics.map((t) =>
                            editingTopicId === t.id ? (
                              <div
                                key={t.id}
                                className="p-3 rounded-lg bg-surface-container-lowest border border-outline-variant space-y-2"
                              >
                                <input
                                  type="text"
                                  value={editingTopicTitle}
                                  onChange={(e) =>
                                    setEditingTopicTitle(e.target.value)
                                  }
                                  className="w-full h-8 px-2.5 border border-outline-variant rounded-lg text-body-sm"
                                />
                                <textarea
                                  rows={3}
                                  value={editingTopicDesc}
                                  onChange={(e) =>
                                    setEditingTopicDesc(e.target.value)
                                  }
                                  className="w-full p-2 border border-outline-variant rounded-lg text-body-sm"
                                />
                                <div className="flex items-center gap-2">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      handleSaveSyllabusTopic(sv.id, t.id)
                                    }
                                    className="px-3 py-1 rounded-lg bg-primary-container text-on-primary text-label-sm"
                                  >
                                    Save
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => setEditingTopicId(null)}
                                    className="px-3 py-1 rounded-lg border border-outline-variant text-label-sm"
                                  >
                                    Cancel
                                  </button>
                                </div>
                              </div>
                            ) : (
                              <div
                                key={t.id}
                                className="p-2.5 rounded-lg bg-surface-container-lowest border border-outline-variant/80 flex items-start justify-between gap-2"
                              >
                                <div className="space-y-0.5">
                                  <p className="font-medium text-on-surface">
                                    {t.title}
                                  </p>
                                  {t.description && (
                                    <p className="text-on-surface-variant whitespace-pre-wrap">
                                      {t.description}
                                    </p>
                                  )}
                                </div>
                                <button
                                  type="button"
                                  onClick={() => startEditingTopic(t)}
                                  className="px-2 py-1 rounded border border-outline-variant text-label-sm text-primary hover:bg-surface-container-low shrink-0"
                                >
                                  Edit
                                </button>
                              </div>
                            )
                          )}
                        </div>
                      ) : (
                        <ul className="list-disc pl-5 mt-1 text-on-surface-variant">
                          {sortedTopics.map((t) => (
                            <li key={t.id}>
                              <span className="font-medium text-on-surface">
                                {t.title}
                              </span>
                              {t.description ? ` — ${t.description}` : ""}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
              </>
            )}
          </section>
          </div>
        </div>
      )}

      {/* TAB 3: Review Queue */}
      {activeTab === "review" && (
        <div className="space-y-6">
          <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-headline-sm text-on-surface">
                Review Extracted Questions
              </h2>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={reviewPaperId}
                  onChange={(e) => setReviewPaperId(e.target.value)}
                  className="h-9 px-3 border border-outline-variant rounded-xl text-body-sm"
                >
                  <option value="">Select uploaded paper</option>
                  {papers.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.subject_code} · {p.branch_code} Sem {p.semester_number} (
                      {p.exam_year})
                    </option>
                  ))}
                </select>
                {visibleReviewQuestions.length > 0 && (
                  <button
                    type="button"
                    onClick={handleVerifyAndPublishAllQuestions}
                    className="h-9 px-3 rounded-xl bg-primary-container text-on-primary text-label-md hover:bg-primary"
                  >
                    Verify &amp; Publish All ({visibleReviewQuestions.length})
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => toggleSection("review-questions")}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-surface-container-low border border-outline-variant text-label-sm text-on-surface-variant hover:text-primary"
                >
                  {collapsedSections["review-questions"] ? (
                    <>
                      <Maximize2 className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Maximize</span>
                    </>
                  ) : (
                    <>
                      <Minimize2 className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>Minimize</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {!collapsedSections["review-questions"] && (
              visibleReviewQuestions.length === 0 ? (
              <p className="text-body-sm text-on-surface-variant">
                No extracted questions for this paper yet. Run Extract Questions first.
              </p>
            ) : (
              <div className="space-y-3">
                {visibleReviewQuestions.map((q) => (
                  <div
                    key={q.id}
                    className="p-4 rounded-xl border border-outline-variant bg-surface-container-low/40 space-y-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2 text-label-sm text-on-surface-variant">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-surface-container-lowest border border-outline-variant tabular-nums">
                          Page {q.page_number}
                        </span>
                        {q.exam_group && (
                          <span className="px-2 py-0.5 rounded bg-primary-fixed text-on-primary-fixed-variant">
                            Group {q.exam_group}
                          </span>
                        )}
                        {q.extraction_method && (
                          <span className="px-2 py-0.5 rounded bg-surface-container text-on-surface-variant">
                            {q.extraction_method}
                          </span>
                        )}
                      </div>
                      <Link
                        href={`/papers/${q.question_paper_id}`}
                        className="text-primary hover:underline"
                      >
                        View Original PDF
                      </Link>
                    </div>
                    {q.validation_warnings && q.validation_warnings.length > 0 && (
                      <div className="p-2.5 rounded-lg bg-error-container/50 border border-error/30 text-on-error-container text-body-sm space-y-0.5">
                        {q.validation_warnings.map((warn, wIdx) => (
                          <p key={wIdx}>Warning: {warn}</p>
                        ))}
                      </div>
                    )}
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                      <input
                        type="text"
                        value={q.question_number}
                        onChange={(e) =>
                          setReviewQuestions((prev) =>
                            prev.map((item) =>
                              item.id === q.id
                                ? { ...item, question_number: e.target.value }
                                : item
                            )
                          )
                        }
                        className="h-8 px-2 border border-outline-variant rounded-lg text-body-sm"
                      />
                      <input
                        type="number"
                        value={q.marks}
                        onChange={(e) =>
                          setReviewQuestions((prev) =>
                            prev.map((item) =>
                              item.id === q.id
                                ? { ...item, marks: Number(e.target.value) }
                                : item
                            )
                          )
                        }
                        className="h-8 px-2 border border-outline-variant rounded-lg text-body-sm tabular-nums"
                      />
                      <select
                        value={q.review_status}
                        onChange={(e) =>
                          setReviewQuestions((prev) =>
                            prev.map((item) =>
                              item.id === q.id
                                ? { ...item, review_status: e.target.value }
                                : item
                            )
                          )
                        }
                        className="h-8 px-2 border border-outline-variant rounded-lg text-body-sm"
                      >
                        <option value="needs_review">needs_review</option>
                        <option value="admin_reviewed">admin_reviewed</option>
                        <option value="verified">verified</option>
                      </select>
                      <label className="inline-flex items-center gap-2 text-body-sm px-2">
                        <input
                          type="checkbox"
                          checked={q.is_published}
                          onChange={(e) =>
                            setReviewQuestions((prev) =>
                              prev.map((item) =>
                                item.id === q.id
                                  ? { ...item, is_published: e.target.checked }
                                  : item
                              )
                            )
                          }
                        />
                        Published
                      </label>
                      <button
                        type="button"
                        onClick={() => handleSaveQuestion(q)}
                        className="h-8 px-3 rounded-lg bg-primary-container text-on-primary text-label-md hover:bg-primary"
                      >
                        Save
                      </button>
                    </div>
                    <textarea
                      rows={2}
                      value={q.question_text}
                      onChange={(e) =>
                        setReviewQuestions((prev) =>
                          prev.map((item) =>
                            item.id === q.id
                              ? { ...item, question_text: e.target.value }
                              : item
                          )
                        )
                      }
                      className="w-full p-2.5 border border-outline-variant rounded-lg text-body-md bg-surface-container-lowest"
                    />
                  </div>
                ))}
              </div>
              )
            )}
          </section>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-3">
              <h2 className="text-headline-sm text-on-surface">
                Uncertain Topic Mappings ({mappingReviews.length})
              </h2>
              {mappingReviews.length === 0 ? (
                <p className="text-body-sm text-on-surface-variant">
                  No topic mappings pending review.
                </p>
              ) : (
                mappingReviews.map((m) => (
                  <div
                    key={m.id}
                    className="p-3 rounded-lg border border-outline-variant flex items-center justify-between gap-2 text-body-sm"
                  >
                    <div>
                      <p className="font-medium text-on-surface">{m.topic_title}</p>
                      <p className="text-on-surface-variant tabular-nums">
                        Score: {m.confidence_score ?? "—"}
                      </p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleApproveMapping(m.id)}
                        className="px-2.5 py-1 rounded bg-primary-container text-on-primary text-label-sm"
                      >
                        Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteMapping(m.id)}
                        className="p-1.5 rounded border border-outline-variant text-error"
                        aria-label="Remove mapping"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </section>

            <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-3">
              <h2 className="text-headline-sm text-on-surface">
                Question Similarity Links ({similarityReviews.length})
              </h2>
              {similarityReviews.length === 0 ? (
                <p className="text-body-sm text-on-surface-variant">
                  No similarity links pending confirmation.
                </p>
              ) : (
                similarityReviews.map((s) => (
                  <div
                    key={s.id}
                    className="p-3 rounded-lg border border-outline-variant space-y-2 text-body-sm"
                  >
                    <p className="text-on-surface">{s.source_question}</p>
                    <p className="text-on-surface-variant">{s.target_question}</p>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleConfirmSimilarity(s.id, "identical")}
                        className="px-2.5 py-1 rounded bg-primary-container text-on-primary text-label-sm"
                      >
                        Confirm Identical
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          handleConfirmSimilarity(s.id, "conceptually_similar")
                        }
                        className="px-2.5 py-1 rounded border border-outline-variant text-label-sm text-on-surface"
                      >
                        Mark Conceptually Similar
                      </button>
                    </div>
                  </div>
                ))
              )}
            </section>
          </div>

          <section className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-headline-sm text-on-surface flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-primary" aria-hidden="true" />
                Cached AI Answers Review ({answerReviews.length})
              </h2>
              <select
                value={answerStatusFilter}
                onChange={(e) => setAnswerStatusFilter(e.target.value)}
                className="h-9 px-3 border border-outline-variant rounded-xl text-body-sm"
              >
                <option value="ai_generated">ai_generated</option>
                <option value="admin_reviewed">admin_reviewed</option>
                <option value="verified">verified</option>
              </select>
            </div>

            {answerReviews.length === 0 ? (
              <p className="text-body-sm text-on-surface-variant">
                No cached AI answers in status &quot;{answerStatusFilter}&quot;.
              </p>
            ) : (
              <div className="space-y-3">
                {answerReviews.map((ans) => (
                  <div
                    key={ans.id}
                    className="p-4 rounded-xl border border-outline-variant space-y-2"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-label-md text-primary tabular-nums">
                        {ans.marks_target} Marks · {ans.model_provider}/
                        {ans.model_name} ({ans.language})
                      </span>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() =>
                            handleVerifyAnswer(ans.id, "admin_reviewed")
                          }
                          className="px-2.5 py-1 rounded border border-outline-variant text-label-sm"
                        >
                          Mark Reviewed
                        </button>
                        <button
                          type="button"
                          onClick={() => handleVerifyAnswer(ans.id, "verified")}
                          className="px-2.5 py-1 rounded bg-primary-container text-on-primary text-label-sm"
                        >
                          Mark Verified
                        </button>
                      </div>
                    </div>
                    <p className="text-body-md text-on-surface">
                      {ans.answer_payload.summary}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 4: Private Analytics */}
      {activeTab === "analytics" && analytics && (
        <div className="space-y-6">
          <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: "Total Page Views", value: analytics.total_page_views },
              { label: "Total Visits", value: analytics.total_visits },
              {
                label: "Est. Unique Visitors",
                value: analytics.estimated_unique_visitors,
              },
              {
                label: "New / Returning",
                value: `${analytics.new_visitors} / ${analytics.returning_visitors}`,
              },
            ].map((card) => (
              <div
                key={card.label}
                className="bg-surface-container-lowest border border-outline-variant rounded-xl p-5"
              >
                <p className="text-label-sm text-on-surface-variant">
                  {card.label}
                </p>
                <p className="text-headline-md text-on-surface tabular-nums mt-1">
                  {card.value}
                </p>
              </div>
            ))}
          </section>

          <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-3">
              <h2 className="text-headline-sm text-on-surface">
                Traffic Windows &amp; AI Cache Status
              </h2>
              <div className="text-body-md text-on-surface space-y-1 tabular-nums">
                <p>Daily events (24h): {analytics.traffic.daily_events}</p>
                <p>Weekly events (7d): {analytics.traffic.weekly_events}</p>
                <p>Monthly events (30d): {analytics.traffic.monthly_events}</p>
              </div>
              <div className="pt-3 border-t border-outline-variant text-body-sm text-on-surface-variant space-y-1 tabular-nums">
                <p className="font-medium text-on-surface">
                  Cached AI Answers by Verification Status:
                </p>
                {Object.keys(analytics.ai_cache_by_status).length === 0 ? (
                  <p>No cached AI answers yet.</p>
                ) : (
                  Object.entries(analytics.ai_cache_by_status).map(
                    ([k, count]) => (
                      <p key={k}>
                        {k}: {count}
                      </p>
                    )
                  )
                )}
              </div>
            </div>

            <div className="bg-surface-container-lowest border border-outline-variant rounded-xl p-6 space-y-3">
              <h2 className="text-headline-sm text-on-surface">
                Top Subjects &amp; Papers
              </h2>
              <div className="space-y-2 text-body-sm tabular-nums">
                <p className="font-medium text-on-surface">Most Visited Subjects</p>
                {analytics.top_subjects.length === 0 ? (
                  <p className="text-on-surface-variant">No subject views recorded yet.</p>
                ) : (
                  analytics.top_subjects.map((s) => (
                    <p key={s.entity_id}>
                      {s.entity_id}: {s.views} views
                    </p>
                  ))
                )}

                <p className="font-medium text-on-surface pt-2">
                  Most Viewed &amp; Downloaded Papers
                </p>
                {analytics.top_papers.length === 0 ? (
                  <p className="text-on-surface-variant">No paper views/downloads recorded yet.</p>
                ) : (
                  analytics.top_papers.map((p) => (
                    <p key={p.entity_id}>
                      {p.entity_id}: {p.views} views, {p.downloads} downloads
                    </p>
                  ))
                )}
              </div>
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
