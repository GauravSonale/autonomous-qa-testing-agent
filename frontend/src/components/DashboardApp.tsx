"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Bug,
  CheckCircle2,
  Clock,
  Code2,
  Download,
  Eye,
  FlaskConical,
  FolderKanban,
  History,
  LayoutDashboard,
  LogOut,
  Moon,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings,
  ShieldAlert,
  Sparkles,
  Sun,
  Terminal,
  Trash2,
  Users,
  XCircle,
} from "lucide-react";
import {
  API_URL,
  apiFetch,
  clearTokens,
  downloadAuthorizedFile,
  getToken,
  WS_URL,
} from "@/lib/api";
import type {
  AIAgentItem,
  BugItem,
  DashboardOverview,
  ProjectItem,
  ReportItem,
  TestCaseItem,
  TestExecutionItem,
  UserProfile,
} from "@/lib/types";
import { AnalyticsCharts } from "./AnalyticsCharts";
import { AuthGate } from "./AuthGate";
import { StatCard } from "./StatCard";

type SectionKey =
  | "overview"
  | "projects"
  | "agents"
  | "test-cases"
  | "execution"
  | "bugs"
  | "automation"
  | "analytics"
  | "history"
  | "settings";

const NAV_ITEMS: Array<{ key: SectionKey; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { key: "overview", label: "Overview", icon: LayoutDashboard },
  { key: "projects", label: "Projects", icon: FolderKanban },
  { key: "agents", label: "AI Testing Agents", icon: Bot },
  { key: "test-cases", label: "Test Cases", icon: FlaskConical },
  { key: "execution", label: "Test Execution", icon: Play },
  { key: "bugs", label: "Bug Reports", icon: Bug },
  { key: "automation", label: "Automation", icon: Terminal },
  { key: "analytics", label: "Analytics", icon: BarChart3 },
  { key: "history", label: "Test History", icon: History },
  { key: "settings", label: "Settings", icon: Settings },
];

export function DashboardApp() {
  const [authenticated, setAuthenticated] = useState<boolean>(false);
  const [checkingAuth, setCheckingAuth] = useState<boolean>(true);
  const [activeSection, setActiveSection] = useState<SectionKey>("overview");
  const [darkMode, setDarkMode] = useState<boolean>(true);
  const [toast, setToast] = useState<string>("");

  const [user, setUser] = useState<UserProfile | null>(null);
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<number | null>(null);
  const [agents, setAgents] = useState<AIAgentItem[]>([]);
  const [extensions, setExtensions] = useState<Array<{ key: string; name: string; category: string; description: string }>>([]);
  const [testCases, setTestCases] = useState<TestCaseItem[]>([]);
  const [executions, setExecutions] = useState<TestExecutionItem[]>([]);
  const [bugs, setBugs] = useState<BugItem[]>([]);
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [history, setHistory] = useState<Array<Record<string, unknown>>>([]);
  const [schedules, setSchedules] = useState<Array<{ id: number; name: string; cron_expression: string; is_active: boolean; project_id: number; last_run_at?: string | null; next_run_at?: string | null }>>([]);
  const [apiConfigs, setApiConfigs] = useState<Array<{ id: number; name: string; endpoint_url: string; http_method: string; expected_status: number }>>([]);
  const [notifications, setNotifications] = useState<Array<{ id: number; title: string; message: string; level: string; is_read: boolean; created_at: string }>>([]);
  const [showNotifPanel, setShowNotifPanel] = useState<boolean>(false);
  const [agentTasks, setAgentTasks] = useState<Array<{ id: number; agent_name: string; task_name: string; status: string; duration_ms: number; created_at: string }>>([]);
  const [recommendations, setRecommendations] = useState<Array<{ project: string; priority: string; area: string; recommendation: string }>>([]);
  const [suites, setSuites] = useState<Array<{ id: number; project_id: number; name: string; suite_type: string }>>([]);
  const [selectedSuiteId, setSelectedSuiteId] = useState<number | null>(null);
  const [suiteName, setSuiteName] = useState("");
  const [suiteType, setSuiteType] = useState("functional");
  const [previewScript, setPreviewScript] = useState<{ title: string; script: string } | null>(null);
  const [expandedExecId, setExpandedExecId] = useState<number | null>(null);
  const [execResults, setExecResults] = useState<Array<{ id: number; test_title: string; status: string; duration_ms: number; error_message: string; logs: string[]; console_errors: Array<Record<string, unknown>>; network_failures: Array<Record<string, unknown>>; screenshots: Array<{ id: number; caption: string; url: string }> }>>([]);
  const [adminUsers, setAdminUsers] = useState<UserProfile[]>([]);
  const [auditLogs, setAuditLogs] = useState<Array<{ id: number; action: string; resource_type: string; resource_id: string | null; user_id: number | null; created_at: string }>>([]);
  const [liveEvents, setLiveEvents] = useState<Array<{ event: string; timestamp: string; data: Record<string, unknown> }>>([]);
  const [busyAction, setBusyAction] = useState<string>("");

  // Forms state
  const [projName, setProjName] = useState("");
  const [projUrl, setProjUrl] = useState("");
  const [projDesc, setProjDesc] = useState("");
  const [permConfirmed, setPermConfirmed] = useState(true);

  const [nlPrompt, setNlPrompt] = useState("");
  const [manualTitle, setManualTitle] = useState("");
  const [manualPriority, setManualPriority] = useState("high");
  const [manualType, setManualType] = useState("functional");
  const [manualExpected, setManualExpected] = useState("");

  const [apiName, setApiName] = useState("");
  const [apiUrl, setApiUrl] = useState("");
  const [apiMethod, setApiMethod] = useState("GET");
  const [apiExpectedStatus, setApiExpectedStatus] = useState(200);

  const [schedName, setSchedName] = useState("");
  const [schedCron, setSchedCron] = useState("0 2 * * *");

  function notify(msg: string) {
    setToast(msg);
    setTimeout(() => setToast(""), 4500);
  }

  useEffect(() => {
    const html = document.documentElement;
    if (darkMode) html.classList.add("dark");
    else html.classList.remove("dark");
  }, [darkMode]);

  const loadAllData = useCallback(async () => {
    try {
      const [me, ov, projs, ags, exts, tasks, cases, execs, bgs, reps, hist, recs, scheds, cfgs, notifs] =
        await Promise.all([
          apiFetch<UserProfile>("/auth/me"),
          apiFetch<DashboardOverview>("/analytics/overview"),
          apiFetch<ProjectItem[]>("/projects"),
          apiFetch<AIAgentItem[]>("/agents"),
          apiFetch<Array<{ key: string; name: string; category: string; description: string }>>("/agents/extensions"),
          apiFetch<Array<{ id: number; agent_name: string; task_name: string; status: string; duration_ms: number; created_at: string }>>("/agents/tasks"),
          apiFetch<TestCaseItem[]>("/test-cases"),
          apiFetch<TestExecutionItem[]>("/executions"),
          apiFetch<BugItem[]>("/bugs"),
          apiFetch<ReportItem[]>("/reports"),
          apiFetch<Array<Record<string, unknown>>>("/analytics/history"),
          apiFetch<Array<{ project: string; priority: string; area: string; recommendation: string }>>("/analytics/recommendations"),
          apiFetch<Array<{ id: number; name: string; cron_expression: string; is_active: boolean; project_id: number; last_run_at?: string | null; next_run_at?: string | null }>>("/schedules"),
          apiFetch<Array<{ id: number; name: string; endpoint_url: string; http_method: string; expected_status: number }>>("/executions/api-configs/list"),
          apiFetch<Array<{ id: number; title: string; message: string; level: string; is_read: boolean; created_at: string }>>("/notifications"),
        ]);
      setUser(me);
      setOverview(ov);
      setProjects(projs);
      setAgents(ags);
      setExtensions(exts);
      setAgentTasks(tasks);
      setTestCases(cases);
      setExecutions(execs);
      setBugs(bgs);
      setReports(reps);
      setHistory(hist);
      setRecommendations(recs);
      setSchedules(scheds);
      setApiConfigs(cfgs);
      setNotifications(notifs);
      const activePid = selectedProjectId || (projs.length > 0 ? projs[0].id : null);
      if (projs.length > 0 && !selectedProjectId) {
        setSelectedProjectId(projs[0].id);
      }
      if (activePid) {
        const sList = await apiFetch<Array<{ id: number; project_id: number; name: string; suite_type: string }>>(`/projects/${activePid}/suites`);
        setSuites(sList);
      }
      if (me.role_name === "admin") {
        const [uList, aLogs] = await Promise.all([
          apiFetch<UserProfile[]>("/auth/users"),
          apiFetch<Array<{ id: number; action: string; resource_type: string; resource_id: string | null; user_id: number | null; created_at: string }>>("/auth/audit-logs"),
        ]);
        setAdminUsers(uList);
        setAuditLogs(aLogs);
      }
      setAuthenticated(true);
    } catch {
      setAuthenticated(false);
    } finally {
      setCheckingAuth(false);
    }
  }, [selectedProjectId]);

  useEffect(() => {
    if (getToken()) {
      loadAllData();
    } else {
      setCheckingAuth(false);
    }
  }, [loadAllData]);

  // Connect live WebSocket stream
  useEffect(() => {
    if (!authenticated) return;
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(`${WS_URL}/executions/ws/live`);
      ws.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data);
          setLiveEvents((prev) => [parsed, ...prev].slice(0, 25));
        } catch {
          // ignore
        }
      };
    } catch {
      // ignore ws failure in headless unit tests
    }
    return () => {
      ws?.close();
    };
  }, [authenticated]);

  async function handleCreateProject(e: React.FormEvent) {
    e.preventDefault();
    setBusyAction("create-project");
    try {
      const created = await apiFetch<ProjectItem>("/projects", {
        method: "POST",
        body: JSON.stringify({
          name: projName,
          base_url: projUrl,
          description: projDesc,
          permission_confirmed: permConfirmed,
        }),
      });
      setProjName("");
      setProjUrl("");
      setProjDesc("");
      setSelectedProjectId(created.id);
      await loadAllData();
      notify(`Project '${created.name}' registered.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create project");
    } finally {
      setBusyAction("");
    }
  }

  async function handleScanProject(projectId: number) {
    setBusyAction(`scan-${projectId}`);
    try {
      await apiFetch(`/projects/${projectId}/scan`, { method: "POST" });
      await loadAllData();
      notify("Autonomous Playwright website scan completed.");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Website scan failed");
    } finally {
      setBusyAction("");
    }
  }

  async function handleGenerateAITests(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProjectId) return notify("Select or create a project first.");
    setBusyAction("generate-ai");
    try {
      const res = await apiFetch<{ generated_count: number; ai_mode: string }>("/test-cases/generate-ai", {
        method: "POST",
        body: JSON.stringify({
          project_id: selectedProjectId,
          natural_language_prompt: nlPrompt,
          include_negative: true,
          include_boundary: true,
          max_cases: 6,
        }),
      });
      setNlPrompt("");
      await loadAllData();
      notify(`Generated ${res.generated_count} test cases (${res.ai_mode} mode).`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "AI generation failed");
    } finally {
      setBusyAction("");
    }
  }

  async function handleCreateManualTest(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProjectId) return notify("Select a project first.");
    setBusyAction("create-manual");
    try {
      await apiFetch("/test-cases", {
        method: "POST",
        body: JSON.stringify({
          project_id: selectedProjectId,
          title: manualTitle,
          test_type: manualType,
          priority: manualPriority,
          expected_result: manualExpected,
        }),
      });
      setManualTitle("");
      setManualExpected("");
      await loadAllData();
      notify("Manual test case added.");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create test case");
    } finally {
      setBusyAction("");
    }
  }

  async function handleRunExecution(projectId?: number) {
    const pid = projectId || selectedProjectId;
    if (!pid) return notify("Select a project to execute.");
    setBusyAction("run-exec");
    try {
      const execRes = await apiFetch<TestExecutionItem>("/executions/run", {
        method: "POST",
        body: JSON.stringify({ project_id: pid, execution_mode: "full_pipeline" }),
      });
      await loadAllData();
      notify(
        `Execution #${execRes.id} finished: ${execRes.passed_tests}/${execRes.total_tests} passed.`
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Execution failed");
    } finally {
      setBusyAction("");
    }
  }

  async function handleUpdateBugStatus(bugId: number, status: string) {
    try {
      await apiFetch(`/bugs/${bugId}`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      await loadAllData();
      notify(`Bug #${bugId} marked as ${status}.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Update failed");
    }
  }

  async function handleCreateApiConfig(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProjectId) return notify("Select a project first.");
    try {
      await apiFetch("/executions/api-configs", {
        method: "POST",
        body: JSON.stringify({
          project_id: selectedProjectId,
          name: apiName,
          endpoint_url: apiUrl,
          http_method: apiMethod,
          expected_status: Number(apiExpectedStatus),
        }),
      });
      setApiName("");
      setApiUrl("");
      await loadAllData();
      notify("API endpoint test configuration saved.");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to save API config");
    }
  }

  async function handleRunApiTest(configId: number) {
    setBusyAction(`api-${configId}`);
    try {
      const res = await apiFetch<{ status: string; status_code: number; duration_ms: number }>(
        `/executions/api-configs/${configId}/test`,
        { method: "POST" }
      );
      notify(`API Check ${res.status.toUpperCase()} (HTTP ${res.status_code} in ${res.duration_ms}ms)`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "API test error");
    } finally {
      setBusyAction("");
    }
  }

  async function handleCreateSchedule(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProjectId) return notify("Select a project first.");
    try {
      await apiFetch("/schedules", {
        method: "POST",
        body: JSON.stringify({
          project_id: selectedProjectId,
          name: schedName,
          cron_expression: schedCron,
        }),
      });
      setSchedName("");
      await loadAllData();
      notify("Test schedule created.");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Schedule error");
    }
  }

  async function handleCreateSuite(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedProjectId) return notify("Select a project first.");
    try {
      const created = await apiFetch<{ id: number; name: string }>("/projects/suites", {
        method: "POST",
        body: JSON.stringify({
          project_id: selectedProjectId,
          name: suiteName,
          suite_type: suiteType,
        }),
      });
      setSuiteName("");
      setSelectedSuiteId(created.id);
      await loadAllData();
      notify(`Test suite '${created.name}' created.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to create suite");
    }
  }

  async function handleInspectExecution(executionId: number) {
    if (expandedExecId === executionId) {
      setExpandedExecId(null);
      return;
    }
    try {
      const rows = await apiFetch<typeof execResults>(`/executions/${executionId}/results`);
      setExecResults(rows);
      setExpandedExecId(executionId);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to load execution results");
    }
  }

  async function handleMarkNotifRead(notifId: number) {
    try {
      await apiFetch(`/notifications/${notifId}/read`, { method: "POST" });
      await loadAllData();
    } catch {
      // ignore
    }
  }

  async function handleRunScheduleNow(scheduleId: number) {
    setBusyAction(`sched-run-${scheduleId}`);
    try {
      const res = await apiFetch<{ execution_id: number }>(`/schedules/${scheduleId}/run-now`, {
        method: "POST",
      });
      await loadAllData();
      notify(`Scheduled suite ran as Execution #${res.execution_id}.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to run schedule");
    } finally {
      setBusyAction("");
    }
  }

  async function handleAdminRoleChange(userId: number, roleName: string) {
    try {
      await apiFetch(`/auth/users/${userId}`, {
        method: "PATCH",
        body: JSON.stringify({ role_name: roleName }),
      });
      await loadAllData();
      notify(`Updated user #${userId} role to ${roleName}.`);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to update user role");
    }
  }

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300">
        Loading Autonomous QA Control Plane...
      </div>
    );
  }

  if (!authenticated) {
    return <AuthGate onAuthenticated={loadAllData} />;
  }

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Sidebar */}
      <aside className="hidden md:flex w-64 flex-col border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/90">
        <div className="flex items-center gap-2.5 px-5 py-4 border-b border-slate-200 dark:border-slate-800">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold leading-tight">Autonomous QA</p>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              AI Testing Platform
            </p>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1">
          {NAV_ITEMS.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              onClick={() => setActiveSection(key)}
              className={`w-full flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                activeSection === key
                  ? "bg-indigo-600 text-white shadow-sm"
                  : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
              }`}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </nav>

        <div className="p-4 border-t border-slate-200 dark:border-slate-800 text-xs">
          <p className="font-semibold truncate">{user?.full_name}</p>
          <p className="text-slate-500 dark:text-slate-400 truncate">
            {user?.email} ({user?.role_name})
          </p>
          <button
            onClick={() => {
              clearTokens();
              setAuthenticated(false);
            }}
            className="mt-3 flex items-center gap-1.5 text-rose-500 hover:text-rose-400 font-medium"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Topbar */}
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 backdrop-blur px-6 py-3">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-semibold capitalize">
              {NAV_ITEMS.find((n) => n.key === activeSection)?.label}
            </h2>
            {overview && (
              <span className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-0.5 text-[11px] font-medium text-indigo-400">
                AI Mode: {overview.ai_mode}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2.5">
            {projects.length > 0 && (
              <select
                value={selectedProjectId ?? ""}
                onChange={(e) => setSelectedProjectId(Number(e.target.value))}
                aria-label="Active Project"
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-1.5 text-xs font-medium"
              >
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            )}

            <button
              onClick={() => handleRunExecution()}
              disabled={busyAction === "run-exec" || projects.length === 0}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 px-3.5 py-1.5 text-xs font-semibold text-white transition"
            >
              <Play className="h-3.5 w-3.5" />
              {busyAction === "run-exec" ? "Running Agents..." : "One-Click Run"}
            </button>

            <button
              onClick={() => setShowNotifPanel((s) => !s)}
              aria-label="Notifications"
              className="relative rounded-lg border border-slate-300 dark:border-slate-700 p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Bell className="h-4 w-4" />
              {notifications.filter((n) => !n.is_read).length > 0 && (
                <span className="absolute -top-1 -right-1 flex h-4 w-4 items-center justify-center rounded-full bg-rose-500 text-[10px] font-bold text-white">
                  {notifications.filter((n) => !n.is_read).length}
                </span>
              )}
            </button>

            <button
              onClick={() => loadAllData()}
              aria-label="Refresh dashboard"
              className="rounded-lg border border-slate-300 dark:border-slate-700 p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <RefreshCw className="h-4 w-4" />
            </button>

            <button
              onClick={() => setDarkMode((d) => !d)}
              aria-label="Toggle theme"
              className="rounded-lg border border-slate-300 dark:border-slate-700 p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </div>
        </header>

        {/* Mobile Nav */}
        <div className="flex md:hidden overflow-x-auto gap-2 px-4 py-2 border-b border-slate-200 dark:border-slate-800">
          {NAV_ITEMS.map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setActiveSection(key)}
              className={`shrink-0 rounded-full px-3 py-1 text-xs font-medium ${
                activeSection === key
                  ? "bg-indigo-600 text-white"
                  : "bg-slate-200 dark:bg-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {showNotifPanel && (
          <div className="mx-6 mt-4 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 shadow-lg">
            <div className="flex items-center justify-between mb-2">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Notifications ({notifications.length})
              </h3>
              <button
                onClick={() => setShowNotifPanel(false)}
                className="text-xs text-slate-400 hover:text-white"
              >
                Close
              </button>
            </div>
            {notifications.length === 0 ? (
              <p className="text-xs text-slate-500">No notifications yet.</p>
            ) : (
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {notifications.map((n) => (
                  <div
                    key={n.id}
                    className={`flex items-start justify-between gap-3 rounded-lg border px-3 py-2 text-xs ${
                      n.is_read
                        ? "border-slate-800 opacity-60"
                        : "border-indigo-500/30 bg-indigo-500/5"
                    }`}
                  >
                    <div>
                      <p className="font-semibold">{n.title}</p>
                      <p className="text-slate-400">{n.message}</p>
                    </div>
                    {!n.is_read && (
                      <button
                        onClick={() => handleMarkNotifRead(n.id)}
                        className="shrink-0 text-indigo-400 hover:underline"
                      >
                        Mark read
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {toast && (
          <div className="mx-6 mt-4 rounded-lg border border-indigo-500/40 bg-indigo-500/10 px-4 py-2.5 text-sm text-indigo-300">
            {toast}
          </div>
        )}

        <main className="flex-1 p-6 space-y-6">
          {/* OVERVIEW */}
          {activeSection === "overview" && overview && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <StatCard title="Total Projects" value={overview.total_projects} icon={FolderKanban} accent="indigo" />
                <StatCard title="Total Test Cases" value={overview.total_test_cases} icon={FlaskConical} accent="violet" />
                <StatCard title="Passed Tests" value={overview.passed_tests} icon={CheckCircle2} accent="emerald" />
                <StatCard title="Failed Tests" value={overview.failed_tests} icon={XCircle} accent="rose" />
                <StatCard title="Pending Tests" value={overview.pending_tests} icon={Clock} accent="amber" />
                <StatCard title="Detected Bugs" value={overview.detected_bugs} icon={Bug} accent="rose" />
                <StatCard title="Test Coverage" value={`${overview.test_coverage}%`} icon={Search} accent="sky" />
                <StatCard
                  title="Automation Success Rate"
                  value={`${overview.automation_success_rate}%`}
                  icon={Activity}
                  accent="emerald"
                />
              </div>

              <AnalyticsCharts
                trendSeries={overview.trend_series}
                severityBreakdown={overview.severity_breakdown}
              />

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                  <h3 className="text-sm font-semibold mb-3">Recent Test Executions</h3>
                  <div className="space-y-2.5">
                    {overview.recent_executions.length === 0 ? (
                      <p className="text-sm text-slate-500">No executions yet. Register a project and click One-Click Run.</p>
                    ) : (
                      overview.recent_executions.map((ex) => (
                        <div
                          key={ex.id}
                          className="flex items-center justify-between rounded-lg border border-slate-200 dark:border-slate-800 px-3.5 py-2.5 text-xs"
                        >
                          <div>
                            <p className="font-semibold">Execution #{ex.id}</p>
                            <p className="text-slate-500 truncate max-w-xs">{ex.ai_summary || ex.status}</p>
                          </div>
                          <div className="text-right">
                            <span className="font-semibold text-emerald-400">{ex.passed_tests}P</span>{" "}
                            / <span className="font-semibold text-rose-400">{ex.failed_tests}F</span>
                            <p className="text-slate-500">{ex.duration_ms}ms</p>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                  <h3 className="text-sm font-semibold mb-3">Live Agent Stream (WebSocket)</h3>
                  <div className="space-y-2 max-h-64 overflow-y-auto">
                    {liveEvents.length === 0 ? (
                      <p className="text-sm text-slate-500">
                        Listening on WebSocket feed for real-time execution telemetry...
                      </p>
                    ) : (
                      liveEvents.map((ev, i) => (
                        <div
                          key={i}
                          className="rounded-lg bg-slate-100 dark:bg-slate-950 px-3 py-2 text-xs font-mono"
                        >
                          <span className="text-indigo-400">{ev.event}</span>{" "}
                          <span className="text-slate-400">{JSON.stringify(ev.data)}</span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </>
          )}

          {/* PROJECTS */}
          {activeSection === "projects" && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <form
                onSubmit={handleCreateProject}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-4 h-fit"
              >
                <h3 className="text-sm font-semibold flex items-center gap-2">
                  <Plus className="h-4 w-4 text-indigo-400" /> Register Target Application
                </h3>
                <input
                  required
                  value={projName}
                  onChange={(e) => setProjName(e.target.value)}
                  placeholder="Project Name (e.g. Storefront Portal)"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
                />
                <input
                  required
                  type="url"
                  value={projUrl}
                  onChange={(e) => setProjUrl(e.target.value)}
                  placeholder="https://example.com"
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
                />
                <textarea
                  value={projDesc}
                  onChange={(e) => setProjDesc(e.target.value)}
                  placeholder="Key workflows or QA scope..."
                  rows={3}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm"
                />
                <label className="flex items-start gap-2 text-xs text-slate-400">
                  <input
                    type="checkbox"
                    checked={permConfirmed}
                    onChange={(e) => setPermConfirmed(e.target.checked)}
                    className="mt-0.5"
                  />
                  I confirm ownership or explicit authorization to scan and test this URL.
                </label>
                <button
                  type="submit"
                  disabled={busyAction === "create-project"}
                  className="w-full rounded-lg bg-indigo-600 hover:bg-indigo-500 py-2 text-sm font-semibold text-white"
                >
                  {busyAction === "create-project" ? "Registering..." : "Create Project"}
                </button>
              </form>

              <div className="lg:col-span-2 space-y-4">
                {projects.map((p) => (
                  <div
                    key={p.id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                  >
                    <div>
                      <h4 className="font-semibold text-base">{p.name}</h4>
                      <p className="text-xs text-indigo-400 break-all">{p.base_url}</p>
                      <p className="text-xs text-slate-500 mt-1">{p.description || "No description"}</p>
                      {Boolean(p.scan_summary?.title) && (
                        <p className="text-xs text-emerald-400 mt-1.5">
                          Last Scan: &ldquo;{String(p.scan_summary.title)}&rdquo; | Forms:{" "}
                          {String(p.scan_summary.forms_count ?? 0)} | Links:{" "}
                          {Array.isArray(p.scan_summary.links) ? p.scan_summary.links.length : 0}
                        </p>
                      )}
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        onClick={() => handleScanProject(p.id)}
                        disabled={busyAction === `scan-${p.id}`}
                        className="rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
                      >
                        {busyAction === `scan-${p.id}` ? "Scanning..." : "Scan Website"}
                      </button>
                      <button
                        onClick={() => handleRunExecution(p.id)}
                        className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white"
                      >
                        Run Suite
                      </button>
                      <button
                        onClick={async () => {
                          await apiFetch(`/projects/${p.id}`, { method: "DELETE" });
                          await loadAllData();
                          notify("Project deleted.");
                        }}
                        aria-label={`Delete ${p.name}`}
                        className="rounded-lg border border-rose-500/30 p-1.5 text-rose-400 hover:bg-rose-500/10"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* AI TESTING AGENTS */}
          {activeSection === "agents" && (
            <div className="space-y-6">
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {agents.map((ag) => (
                  <div
                    key={ag.id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5"
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className="inline-flex items-center gap-2 font-semibold text-sm">
                        <Bot className="h-4 w-4 text-indigo-400" /> {ag.name}
                      </span>
                      <span className="rounded-full bg-emerald-500/10 text-emerald-400 px-2 py-0.5 text-[11px] font-medium">
                        {ag.status}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 dark:text-slate-400 mb-3">{ag.role}</p>
                    <div className="flex flex-wrap gap-1.5 mb-3">
                      {ag.capabilities.map((cap) => (
                        <span
                          key={cap}
                          className="rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px]"
                        >
                          {cap}
                        </span>
                      ))}
                    </div>
                    <p className="text-xs text-slate-500">Total Orchestrations: {ag.total_runs}</p>
                  </div>
                ))}
              </div>

              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                <h3 className="text-sm font-semibold mb-3">Recent Agent Task Executions ({agentTasks.length})</h3>
                {agentTasks.length === 0 ? (
                  <p className="text-xs text-slate-500">Run a website scan or test execution to record agent tasks.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                        <tr>
                          <th className="py-2 pr-3">Agent</th>
                          <th className="py-2 pr-3">Task</th>
                          <th className="py-2 pr-3">Status</th>
                          <th className="py-2">Duration</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                        {agentTasks.slice(0, 12).map((t) => (
                          <tr key={t.id}>
                            <td className="py-2 pr-3 font-medium">{t.agent_name}</td>
                            <td className="py-2 pr-3 text-slate-400">{t.task_name}</td>
                            <td className="py-2 pr-3 text-emerald-400">{t.status}</td>
                            <td className="py-2">{t.duration_ms}ms</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                <h3 className="text-sm font-semibold mb-3">Modular Future Upgrade Extension Points</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                  {extensions.map((ext) => (
                    <div key={ext.key} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
                      <p className="font-semibold text-indigo-400">{ext.name}</p>
                      <p className="text-[11px] uppercase text-slate-500 mt-0.5">{ext.category}</p>
                      <p className="text-slate-400 mt-1">{ext.description}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* TEST CASES */}
          {activeSection === "test-cases" && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="space-y-4">
                <form
                  onSubmit={handleCreateSuite}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3"
                >
                  <h3 className="text-sm font-semibold">Test Suites ({suites.length})</h3>
                  {suites.length > 0 && (
                    <select
                      value={selectedSuiteId ?? ""}
                      onChange={(e) => setSelectedSuiteId(e.target.value ? Number(e.target.value) : null)}
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5 text-xs"
                    >
                      <option value="">All Suites</option>
                      {suites.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.suite_type})
                        </option>
                      ))}
                    </select>
                  )}
                  <div className="flex gap-2">
                    <input
                      required
                      value={suiteName}
                      onChange={(e) => setSuiteName(e.target.value)}
                      placeholder="New suite name"
                      className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs"
                    />
                    <select
                      value={suiteType}
                      onChange={(e) => setSuiteType(e.target.value)}
                      className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5 text-xs"
                    >
                      <option value="functional">Functional</option>
                      <option value="ui">UI</option>
                      <option value="api">API</option>
                      <option value="regression">Regression</option>
                    </select>
                  </div>
                  <button
                    type="submit"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 py-1.5 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    Create Test Suite
                  </button>
                </form>

                <form
                  onSubmit={handleGenerateAITests}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3"
                >
                  <h3 className="text-sm font-semibold flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-indigo-400" /> AI Test Case Generator
                  </h3>
                  <textarea
                    value={nlPrompt}
                    onChange={(e) => setNlPrompt(e.target.value)}
                    placeholder="Natural language requirement (e.g. Verify login rejects empty password and shows validation alert)..."
                    rows={3}
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs"
                  />
                  <button
                    type="submit"
                    disabled={busyAction === "generate-ai"}
                    className="w-full rounded-lg bg-indigo-600 hover:bg-indigo-500 py-2 text-xs font-semibold text-white"
                  >
                    {busyAction === "generate-ai" ? "Generating..." : "Generate AI Test Suite"}
                  </button>
                </form>

                <form
                  onSubmit={handleCreateManualTest}
                  className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-3"
                >
                  <h3 className="text-sm font-semibold">Create Manual Test Case</h3>
                  <input
                    required
                    value={manualTitle}
                    onChange={(e) => setManualTitle(e.target.value)}
                    placeholder="Test case title"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={manualType}
                      onChange={(e) => setManualType(e.target.value)}
                      className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5 text-xs"
                    >
                      <option value="functional">Functional</option>
                      <option value="ui">UI</option>
                      <option value="api">API</option>
                      <option value="regression">Regression</option>
                    </select>
                    <select
                      value={manualPriority}
                      onChange={(e) => setManualPriority(e.target.value)}
                      className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5 text-xs"
                    >
                      <option value="critical">Critical</option>
                      <option value="high">High</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                  </div>
                  <input
                    value={manualExpected}
                    onChange={(e) => setManualExpected(e.target.value)}
                    placeholder="Expected result"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs"
                  />
                  <button
                    type="submit"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 py-2 text-xs font-semibold hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    Add Test Case
                  </button>
                </form>
              </div>

              <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 overflow-x-auto">
                <h3 className="text-sm font-semibold mb-3">Prioritized Test Cases ({testCases.length})</h3>
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Title</th>
                      <th className="py-2 pr-3">Type</th>
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Priority</th>
                      <th className="py-2 pr-3">Risk</th>
                      <th className="py-2 pr-3">Source</th>
                      <th className="py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                    {testCases
                      .filter((tc) => !selectedSuiteId || tc.suite_id === selectedSuiteId)
                      .map((tc) => (
                      <tr key={tc.id}>
                        <td className="py-2.5 pr-3 font-medium">{tc.title}</td>
                        <td className="py-2.5 pr-3 uppercase">{tc.test_type}</td>
                        <td className="py-2.5 pr-3">{tc.category}</td>
                        <td className="py-2.5 pr-3">
                          <span className="rounded bg-indigo-500/10 text-indigo-400 px-2 py-0.5 font-medium">
                            {tc.priority}
                          </span>
                        </td>
                        <td className="py-2.5 pr-3">{tc.risk_score}</td>
                        <td className="py-2.5 pr-3">{tc.is_ai_generated ? "AI Agent" : "Manual"}</td>
                        <td className="py-2.5 text-right whitespace-nowrap space-x-2">
                          {tc.playwright_script && (
                            <button
                              onClick={() => setPreviewScript({ title: tc.title, script: tc.playwright_script })}
                              className="inline-flex items-center gap-1 text-indigo-400 hover:underline"
                            >
                              <Code2 className="h-3.5 w-3.5" /> Script
                            </button>
                          )}
                          <button
                            onClick={async () => {
                              await apiFetch(`/test-cases/${tc.id}`, { method: "DELETE" });
                              await loadAllData();
                              notify("Test case deleted.");
                            }}
                            className="inline-flex items-center text-rose-400 hover:underline"
                          >
                            Delete
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {previewScript && (
                  <div className="mt-4 rounded-lg border border-indigo-500/40 bg-slate-950 p-4 text-xs">
                    <div className="flex items-center justify-between mb-2">
                      <span className="font-semibold text-indigo-300">
                        Validated Playwright Script: {previewScript.title}
                      </span>
                      <button
                        onClick={() => setPreviewScript(null)}
                        className="text-slate-400 hover:text-white"
                      >
                        Close
                      </button>
                    </div>
                    <pre className="overflow-x-auto text-slate-200 font-mono text-[11px]">
                      {previewScript.script}
                    </pre>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TEST EXECUTION & REPORTS */}
          {activeSection === "execution" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-sm font-semibold">Automated Execution Runs</h3>
                  <button
                    onClick={() => handleRunExecution()}
                    className="rounded-lg bg-indigo-600 hover:bg-indigo-500 px-3 py-1.5 text-xs font-semibold text-white"
                  >
                    Trigger New Run
                  </button>
                </div>
                <div className="space-y-3">
                  {executions.map((ex) => (
                    <div key={ex.id} className="rounded-lg border border-slate-200 dark:border-slate-800 p-4 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-semibold text-sm">
                          Execution #{ex.id} ({ex.execution_mode})
                        </span>
                        <span className="rounded-full bg-emerald-500/10 text-emerald-400 px-2.5 py-0.5 font-medium">
                          {ex.status}
                        </span>
                      </div>
                      <p className="text-slate-400 mt-1">{ex.ai_summary}</p>
                      <div className="mt-2 flex flex-wrap items-center justify-between gap-4 text-slate-400">
                        <div className="flex flex-wrap gap-4">
                          <span>Total: {ex.total_tests}</span>
                          <span className="text-emerald-400">Passed: {ex.passed_tests}</span>
                          <span className="text-rose-400">Failed: {ex.failed_tests}</span>
                          <span>Duration: {ex.duration_ms}ms</span>
                        </div>
                        <button
                          onClick={() => handleInspectExecution(ex.id)}
                          className="inline-flex items-center gap-1 text-indigo-400 hover:underline font-medium"
                        >
                          <Eye className="h-3.5 w-3.5" />
                          {expandedExecId === ex.id ? "Hide Details" : "Inspect Results & Screenshots"}
                        </button>
                      </div>
                      {expandedExecId === ex.id && (
                        <div className="mt-3 space-y-2 border-t border-slate-200 dark:border-slate-800 pt-3">
                          {execResults.map((r) => (
                            <div key={r.id} className="rounded bg-slate-100 dark:bg-slate-950 p-3 space-y-1.5">
                              <div className="flex items-center justify-between">
                                <span className="font-semibold">{r.test_title}</span>
                                <span className={r.status === "passed" ? "text-emerald-400 font-semibold" : "text-rose-400 font-semibold"}>
                                  {r.status.toUpperCase()} ({r.duration_ms}ms)
                                </span>
                              </div>
                              {r.error_message && <p className="text-rose-400">{r.error_message}</p>}
                              {r.logs.length > 0 && (
                                <p className="font-mono text-[11px] text-slate-400">
                                  {r.logs.join(" -> ")}
                                </p>
                              )}
                              {r.screenshots.length > 0 && (
                                <div className="flex flex-wrap gap-2 pt-1">
                                  {r.screenshots.map((shot) => (
                                    <a
                                      key={shot.id}
                                      href={`${API_URL.replace("/api/v1", "")}${shot.url}`}
                                      target="_blank"
                                      rel="noreferrer"
                                      className="inline-flex items-center gap-1 rounded border border-indigo-500/30 px-2 py-0.5 text-[11px] text-indigo-400 hover:bg-indigo-500/10"
                                    >
                                      Screenshot: {shot.caption}
                                    </a>
                                  ))}
                                </div>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                <h3 className="text-sm font-semibold mb-3">Generated QA Reports (PDF & CSV)</h3>
                <div className="space-y-2">
                  {reports.map((rep) => (
                    <div
                      key={rep.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-4 py-3 text-xs"
                    >
                      <div>
                        <p className="font-semibold">{rep.title}</p>
                        <p className="text-slate-400">{rep.summary}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => downloadAuthorizedFile(`/reports/${rep.id}/download/pdf`, `report_${rep.id}.pdf`)}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 dark:border-slate-700 px-2.5 py-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <Download className="h-3.5 w-3.5" /> PDF
                        </button>
                        <button
                          onClick={() => downloadAuthorizedFile(`/reports/${rep.id}/download/csv`, `report_${rep.id}.csv`)}
                          className="inline-flex items-center gap-1 rounded border border-slate-300 dark:border-slate-700 px-2.5 py-1 hover:bg-slate-100 dark:hover:bg-slate-800"
                        >
                          <Download className="h-3.5 w-3.5" /> CSV
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* BUG REPORTS */}
          {activeSection === "bugs" && (
            <div className="space-y-3">
              {bugs.length === 0 ? (
                <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-8 text-center text-sm text-slate-500">
                  No bugs detected across current executions.
                </div>
              ) : (
                bugs.map((b) => (
                  <div
                    key={b.id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <ShieldAlert className="h-4 w-4 text-rose-400" />
                        <h4 className="font-semibold text-sm">{b.title}</h4>
                        <span className="rounded bg-rose-500/15 text-rose-400 px-2 py-0.5 text-[11px] uppercase font-semibold">
                          {b.severity}
                        </span>
                        <span className="rounded bg-slate-200 dark:bg-slate-800 px-2 py-0.5 text-[11px]">
                          {b.category}
                        </span>
                        {b.is_regression && (
                          <span className="rounded bg-amber-500/20 text-amber-300 px-2 py-0.5 text-[11px]">
                            Regression
                          </span>
                        )}
                      </div>
                      <select
                        value={b.status}
                        onChange={(e) => handleUpdateBugStatus(b.id, e.target.value)}
                        className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1 text-xs"
                      >
                        <option value="open">Open</option>
                        <option value="acknowledged">Acknowledged</option>
                        <option value="resolved">Resolved</option>
                        <option value="reopened">Reopened</option>
                      </select>
                    </div>
                    <p className="text-xs text-slate-400 mt-2">{b.description}</p>
                    <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                      <div className="rounded-lg bg-slate-100 dark:bg-slate-950 p-3">
                        <span className="font-semibold text-indigo-400">AI Root Cause:</span>{" "}
                        {b.root_cause}
                      </div>
                      <div className="rounded-lg bg-slate-100 dark:bg-slate-950 p-3">
                        <span className="font-semibold text-emerald-400">Suggested Fix:</span>{" "}
                        {b.suggested_fix}
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {/* AUTOMATION (API TESTING + SCHEDULING) */}
          {activeSection === "automation" && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-4">
                <h3 className="text-sm font-semibold">API Endpoint Automation</h3>
                <form onSubmit={handleCreateApiConfig} className="space-y-3">
                  <input
                    required
                    value={apiName}
                    onChange={(e) => setApiName(e.target.value)}
                    placeholder="Endpoint check name"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs"
                  />
                  <input
                    required
                    type="url"
                    value={apiUrl}
                    onChange={(e) => setApiUrl(e.target.value)}
                    placeholder="https://example.com/api/health"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs"
                  />
                  <div className="grid grid-cols-2 gap-2">
                    <select
                      value={apiMethod}
                      onChange={(e) => setApiMethod(e.target.value)}
                      className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1.5 text-xs"
                    >
                      <option>GET</option>
                      <option>POST</option>
                      <option>PUT</option>
                      <option>DELETE</option>
                    </select>
                    <input
                      type="number"
                      value={apiExpectedStatus}
                      onChange={(e) => setApiExpectedStatus(Number(e.target.value))}
                      className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs"
                    />
                  </div>
                  <button className="w-full rounded-lg bg-indigo-600 py-2 text-xs font-semibold text-white">
                    Save API Check
                  </button>
                </form>

                <div className="space-y-2 pt-2">
                  {apiConfigs.map((cfg) => (
                    <div key={cfg.id} className="flex items-center justify-between rounded border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs">
                      <div>
                        <p className="font-semibold">{cfg.http_method} {cfg.name}</p>
                        <p className="text-slate-400 truncate max-w-xs">{cfg.endpoint_url}</p>
                      </div>
                      <button
                        onClick={() => handleRunApiTest(cfg.id)}
                        className="rounded bg-emerald-600 px-2.5 py-1 text-white font-semibold"
                      >
                        Probe
                      </button>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 space-y-4">
                <h3 className="text-sm font-semibold">Scheduled Regression Runs</h3>
                <form onSubmit={handleCreateSchedule} className="space-y-3">
                  <input
                    required
                    value={schedName}
                    onChange={(e) => setSchedName(e.target.value)}
                    placeholder="Nightly Smoke Regression"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs"
                  />
                  <input
                    required
                    value={schedCron}
                    onChange={(e) => setSchedCron(e.target.value)}
                    placeholder="0 2 * * *"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-xs font-mono"
                  />
                  <button className="w-full rounded-lg bg-indigo-600 py-2 text-xs font-semibold text-white">
                    Create Schedule
                  </button>
                </form>

                <div className="space-y-2 pt-2">
                  {schedules.map((s) => (
                    <div key={s.id} className="flex items-center justify-between rounded border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs">
                      <div>
                        <p className="font-semibold">
                          {s.name}{" "}
                          <span className={s.is_active ? "text-emerald-400" : "text-slate-500"}>
                            ({s.is_active ? "Active" : "Paused"})
                          </span>
                        </p>
                        <p className="font-mono text-slate-400">{s.cron_expression}</p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleRunScheduleNow(s.id)}
                          disabled={busyAction === `sched-run-${s.id}`}
                          className="rounded bg-indigo-600 px-2 py-1 text-white font-semibold hover:bg-indigo-500"
                        >
                          {busyAction === `sched-run-${s.id}` ? "Running..." : "Run Now"}
                        </button>
                        <button
                          onClick={async () => {
                            await apiFetch(`/schedules/${s.id}/toggle`, { method: "PATCH" });
                            await loadAllData();
                          }}
                          className="rounded border border-slate-600 px-2 py-1 hover:bg-slate-800"
                        >
                          {s.is_active ? "Pause" : "Resume"}
                        </button>
                        <button
                          onClick={async () => {
                            await apiFetch(`/schedules/${s.id}`, { method: "DELETE" });
                            await loadAllData();
                          }}
                          className="text-rose-400 hover:underline"
                        >
                          Remove
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* ANALYTICS */}
          {activeSection === "analytics" && overview && (
            <div className="space-y-6">
              <AnalyticsCharts
                trendSeries={overview.trend_series}
                severityBreakdown={overview.severity_breakdown}
              />
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                <h3 className="text-sm font-semibold mb-3">AI Test Coverage Recommendations</h3>
                {recommendations.length === 0 ? (
                  <p className="text-xs text-slate-500">All active projects meet baseline coverage heuristics.</p>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {recommendations.map((rec, idx) => (
                      <div key={idx} className="rounded-lg border border-slate-200 dark:border-slate-800 p-3 text-xs">
                        <div className="flex items-center justify-between mb-1">
                          <span className="font-semibold text-indigo-400">{rec.project} — {rec.area}</span>
                          <span className="uppercase text-[10px] font-bold px-2 py-0.5 rounded bg-amber-500/15 text-amber-400">
                            {rec.priority}
                          </span>
                        </div>
                        <p className="text-slate-400">{rec.recommendation}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* TEST HISTORY */}
          {activeSection === "history" && (
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5 overflow-x-auto">
              <h3 className="text-sm font-semibold mb-3">Historical Execution Records</h3>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 dark:border-slate-800 text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Execution ID</th>
                    <th className="py-2 pr-4">Pass Rate</th>
                    <th className="py-2 pr-4">Total</th>
                    <th className="py-2 pr-4">Passed</th>
                    <th className="py-2 pr-4">Failed</th>
                    <th className="py-2 pr-4">Bugs</th>
                    <th className="py-2">Duration</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                  {history.map((h, i) => (
                    <tr key={i}>
                      <td className="py-2.5 pr-4 font-semibold">#{String(h.execution_id)}</td>
                      <td className="py-2.5 pr-4">{String(h.pass_rate)}%</td>
                      <td className="py-2.5 pr-4">{String(h.total_tests)}</td>
                      <td className="py-2.5 pr-4 text-emerald-400">{String(h.passed_tests)}</td>
                      <td className="py-2.5 pr-4 text-rose-400">{String(h.failed_tests)}</td>
                      <td className="py-2.5 pr-4">{String(h.bugs_detected)}</td>
                      <td className="py-2.5">{String(h.duration_ms)}ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* SETTINGS */}
          {activeSection === "settings" && (
            <div className="space-y-6">
              <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-6 space-y-4 max-w-2xl">
                <h3 className="text-sm font-semibold">Platform Security & AI Configuration</h3>
                <div className="space-y-2 text-xs text-slate-400">
                  <p>
                    <strong className="text-slate-200">Active User:</strong> {user?.email} ({user?.role_name})
                  </p>
                  <p>
                    <strong className="text-slate-200">AI Orchestration Mode:</strong>{" "}
                    {overview?.ai_mode === "openai"
                      ? "Live OpenAI API + LangGraph"
                      : "Safe Deterministic Dev Mode (set OPENAI_API_KEY in .env to enable live LLM synthesis)"}
                  </p>
                  <p>
                    <strong className="text-slate-200">Security Guardrails:</strong> JWT Auth, RBAC, SSRF Metadata Blocking, AST Script Validation, Rate Limiting, and Audit Logging enabled.
                  </p>
                </div>
              </div>

              {user?.role_name === "admin" && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                    <h3 className="text-sm font-semibold flex items-center gap-2 mb-3">
                      <Users className="h-4 w-4 text-indigo-400" /> Admin User & RBAC Management
                    </h3>
                    <div className="space-y-2">
                      {adminUsers.map((u) => (
                        <div key={u.id} className="flex items-center justify-between rounded border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs">
                          <div>
                            <p className="font-semibold">{u.full_name}</p>
                            <p className="text-slate-400">{u.email}</p>
                          </div>
                          <select
                            value={u.role_name}
                            onChange={(e) => handleAdminRoleChange(u.id, e.target.value)}
                            className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2 py-1 text-xs"
                          >
                            <option value="admin">admin</option>
                            <option value="qa_engineer">qa_engineer</option>
                            <option value="viewer">viewer</option>
                          </select>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-5">
                    <h3 className="text-sm font-semibold mb-3">Security Audit Trail</h3>
                    <div className="space-y-1.5 max-h-64 overflow-y-auto text-xs font-mono">
                      {auditLogs.map((log) => (
                        <div key={log.id} className="rounded bg-slate-100 dark:bg-slate-950 px-3 py-1.5">
                          <span className="text-indigo-400">{log.action}</span> | {log.resource_type} #{log.resource_id || "-"} (user #{log.user_id || "-"})
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
