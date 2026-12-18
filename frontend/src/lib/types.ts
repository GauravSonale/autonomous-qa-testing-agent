export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  role_id: number;
  role_name: string;
  created_at: string;
}

export interface ProjectItem {
  id: number;
  owner_id: number;
  name: string;
  description: string;
  base_url: string;
  permission_confirmed: boolean;
  status: string;
  scan_summary: Record<string, unknown>;
  last_scanned_at: string | null;
  created_at: string;
}

export interface TestCaseItem {
  id: number;
  project_id: number;
  suite_id: number | null;
  title: string;
  description: string;
  test_type: string;
  category: string;
  priority: string;
  risk_score: number;
  target_url: string;
  steps: Array<Record<string, unknown>>;
  expected_result: string;
  playwright_script: string;
  is_ai_generated: boolean;
  status: string;
  created_at: string;
}

export interface TestExecutionItem {
  id: number;
  project_id: number;
  execution_mode: string;
  status: string;
  total_tests: number;
  passed_tests: number;
  failed_tests: number;
  skipped_tests: number;
  duration_ms: number;
  ai_summary: string;
  regression_summary: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface BugItem {
  id: number;
  project_id: number;
  execution_id: number | null;
  title: string;
  description: string;
  category: string;
  severity: "critical" | "high" | "medium" | "low";
  status: string;
  fingerprint: string;
  root_cause: string;
  suggested_fix: string;
  is_regression: boolean;
  occurrence_count: number;
  created_at: string;
}

export interface AIAgentItem {
  id: number;
  name: string;
  agent_key: string;
  role: string;
  description: string;
  status: string;
  capabilities: string[];
  total_runs: number;
  last_run_at: string | null;
}

export interface ReportItem {
  id: number;
  project_id: number;
  execution_id: number;
  title: string;
  summary: string;
  metrics: Record<string, number>;
  pdf_path: string | null;
  csv_path: string | null;
  created_at: string;
}

export interface DashboardOverview {
  total_projects: number;
  total_test_cases: number;
  passed_tests: number;
  failed_tests: number;
  pending_tests: number;
  detected_bugs: number;
  test_coverage: number;
  automation_success_rate: number;
  ai_mode: string;
  recent_executions: TestExecutionItem[];
  severity_breakdown: Record<string, number>;
  trend_series: Array<{
    label: string;
    pass_rate: number;
    passed: number;
    failed: number;
    bugs: number;
    duration_ms: number;
  }>;
}
