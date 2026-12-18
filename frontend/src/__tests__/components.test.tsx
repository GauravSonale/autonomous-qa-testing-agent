import React from "react";
import { render, screen, fireEvent } from "@testing-library/react";
import { AuthGate } from "@/components/AuthGate";
import { StatCard } from "@/components/StatCard";
import { AnalyticsCharts } from "@/components/AnalyticsCharts";
import { CheckCircle2 } from "lucide-react";

describe("Frontend SaaS Dashboard Components", () => {
  it("renders StatCard with metric title and value", () => {
    render(
      <StatCard
        title="Passed Tests"
        value={42}
        subtitle="95% pass rate"
        icon={CheckCircle2}
        accent="emerald"
      />
    );
    expect(screen.getByText("Passed Tests")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
    expect(screen.getByText("95% pass rate")).toBeInTheDocument();
  });

  it("renders AuthGate and switches between Sign In and Create Account", () => {
    const onAuth = jest.fn();
    render(<AuthGate onAuthenticated={onAuth} />);
    expect(screen.getByText("Autonomous QA Testing Agent")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Create Account"));
    expect(screen.getByPlaceholderText("Lead QA Engineer")).toBeInTheDocument();
  });

  it("renders AnalyticsCharts empty state when no trend or bugs exist", () => {
    render(
      <AnalyticsCharts
        trendSeries={[]}
        severityBreakdown={{ critical: 0, high: 0, medium: 0, low: 0 }}
      />
    );
    expect(
      screen.getByText("Execute a test run to populate real execution trend telemetry.")
    ).toBeInTheDocument();
    expect(screen.getByText("No defects detected yet.")).toBeInTheDocument();
  });
});

