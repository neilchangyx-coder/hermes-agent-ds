import { useEffect, useMemo, useState } from "react";
import { Play, RefreshCw, Wrench } from "lucide-react";
import { api } from "@/lib/api";
import type {
  ModelOptionProvider,
  PlaygroundOptionsResponse,
  PlaygroundRunResponse,
  ToolsetInfo,
} from "@/lib/api";
import { Button } from "@nous-research/ui/ui/components/button";
import { Spinner } from "@nous-research/ui/ui/components/spinner";
import { Badge } from "@nous-research/ui/ui/components/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { usePageHeader } from "@/contexts/usePageHeader";
import { cn } from "@/lib/utils";

type OutputTab = "response" | "tools" | "messages" | "usage";

const DEFAULT_SYSTEM_PROMPT =
  "You are Hermes Playground. Follow the user's instructions and use tools when helpful.";

function providerLabel(provider: ModelOptionProvider): string {
  const count = provider.total_models ?? provider.models?.length ?? 0;
  return `${provider.name || provider.slug}${count ? ` (${count})` : ""}`;
}

function jsonBlock(value: unknown): string {
  return JSON.stringify(value ?? null, null, 2);
}

function NumberInput({
  label,
  value,
  onChange,
  min,
  max,
  step,
}: {
  label: string;
  value: number;
  onChange(value: number): void;
  min?: number;
  max?: number;
  step?: number;
}) {
  return (
    <label className="space-y-1 text-xs font-medium text-muted-foreground">
      <span>{label}</span>
      <Input
        type="number"
        value={Number.isFinite(value) ? String(value) : ""}
        min={min}
        max={max}
        step={step}
        onChange={(e) => {
          const raw = e.target.value;
          onChange(raw.trim() === "" ? Number.NaN : Number(raw));
        }}
      />
    </label>
  );
}

export default function PlaygroundPage() {
  const { setAfterTitle, setEnd } = usePageHeader();
  const [options, setOptions] = useState<PlaygroundOptionsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PlaygroundRunResponse | null>(null);
  const [tab, setTab] = useState<OutputTab>("response");

  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [enabledToolsets, setEnabledToolsets] = useState<string[]>([]);
  const [enabledTools, setEnabledTools] = useState<string[]>([]);
  const [systemPrompt, setSystemPrompt] = useState(DEFAULT_SYSTEM_PROMPT);
  const [userPrompt, setUserPrompt] = useState("");
  const [maxIterations, setMaxIterations] = useState(8);
  const [skipMemory, setSkipMemory] = useState(true);
  const [saveTrajectory, setSaveTrajectory] = useState(false);
  const [temperature, setTemperature] = useState<number | null>(null);
  const [topP, setTopP] = useState<number | null>(null);

  const providers = options?.models.providers ?? [];
  const selectedProvider = providers.find((p) => p.slug === provider);
  const models = selectedProvider?.models ?? [];
  const toolsets = options?.toolsets ?? [];
  const allTools = options?.tools ?? [];

  const toolsFromSelectedToolsets = useMemo(() => {
    const selected = new Set(enabledToolsets);
    const tools = new Set<string>();
    for (const toolset of toolsets) {
      if (!selected.has(toolset.name)) continue;
      for (const tool of toolset.tools || []) tools.add(tool);
    }
    return [...tools].sort();
  }, [enabledToolsets, toolsets]);

  useEffect(() => {
    setAfterTitle(
      <span className="text-xs text-muted-foreground">
        Isolated agent runs for prompt and tool experiments
      </span>,
    );
    setEnd(null);
    return () => {
      setAfterTitle(null);
      setEnd(null);
    };
  }, [setAfterTitle, setEnd]);

  const loadOptions = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getPlaygroundOptions();
      setOptions(data);
      const defaultProvider = data.defaults.provider || data.models.provider || data.models.providers?.[0]?.slug || "";
      const defaultModel = data.defaults.model || data.models.model || "";
      setProvider(defaultProvider);
      setModel(defaultModel || data.models.providers?.find((p) => p.slug === defaultProvider)?.models?.[0] || "");
      setEnabledToolsets(data.defaults.enabled_toolsets || []);
      setEnabledTools(data.defaults.enabled_tools || []);
      setMaxIterations(data.defaults.max_iterations || 8);
      setSkipMemory(data.defaults.skip_memory ?? true);
      setSaveTrajectory(data.defaults.save_trajectory ?? false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadOptions();
  }, []);

  const toggleToolset = (toolset: ToolsetInfo) => {
    const toolsetTools = new Set(toolset.tools || []);
    setEnabledToolsets((prev) => {
      const checked = prev.includes(toolset.name);
      return checked
        ? prev.filter((name) => name !== toolset.name)
        : [...prev, toolset.name];
    });
    setEnabledTools((prev) => {
      const checked = enabledToolsets.includes(toolset.name);
      if (checked) return prev.filter((name) => !toolsetTools.has(name));
      return [...new Set([...prev, ...(toolset.tools || [])])].sort();
    });
  };

  const toggleTool = (tool: string) => {
    setEnabledTools((prev) =>
      prev.includes(tool)
        ? prev.filter((name) => name !== tool)
        : [...prev, tool].sort(),
    );
  };

  const run = async () => {
    setRunning(true);
    setError(null);
    setResult(null);
    setTab("response");
    try {
      const response = await api.runPlayground({
        provider,
        model,
        system_prompt: systemPrompt,
        user_prompt: userPrompt,
        enabled_toolsets: enabledToolsets,
        enabled_tools: enabledTools,
        disabled_toolsets: [],
        max_iterations: maxIterations,
        skip_memory: skipMemory,
        save_trajectory: saveTrajectory,
        temperature,
        top_p: topP,
      });
      setResult(response);
      if (!response.ok) setError(response.error || "Playground run failed");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRunning(false);
    }
  };

  const onProviderChange = (slug: string) => {
    setProvider(slug);
    const next = providers.find((p) => p.slug === slug);
    setModel(next?.models?.[0] || "");
  };

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Spinner />
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col gap-4 overflow-hidden p-4">
      {error && (
        <div className="border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="grid min-h-0 flex-1 gap-4 xl:grid-cols-[380px_minmax(0,1fr)_minmax(360px,0.9fr)]">
        <Card className="min-h-0 overflow-hidden">
          <CardHeader className="flex-row items-center justify-between space-y-0">
            <CardTitle>Run Settings</CardTitle>
            <Button size="sm" ghost onClick={loadOptions} disabled={running}>
              <RefreshCw className="mr-1 h-3.5 w-3.5" />
              Refresh
            </Button>
          </CardHeader>
          <CardContent className="flex min-h-0 flex-col gap-4 overflow-auto">
            <label className="space-y-1 text-xs font-medium text-muted-foreground">
              <span>Provider</span>
              <select
                className="h-9 w-full border border-border bg-background px-2 text-sm text-foreground"
                value={provider}
                onChange={(e) => onProviderChange(e.target.value)}
              >
                {providers.map((p) => (
                  <option key={p.slug} value={p.slug}>
                    {providerLabel(p)}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs font-medium text-muted-foreground">
              <span>Model</span>
              <select
                className="h-9 w-full border border-border bg-background px-2 text-sm text-foreground"
                value={model}
                onChange={(e) => setModel(e.target.value)}
              >
                {models.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
                {model && !models.includes(model) && <option value={model}>{model}</option>}
              </select>
            </label>

            <div className="grid grid-cols-2 gap-3">
              <NumberInput label="Max iterations" value={maxIterations} min={1} max={50} onChange={setMaxIterations} />
              <NumberInput
                label="Temperature"
                value={temperature ?? Number.NaN}
                min={0}
                max={2}
                step={0.1}
                onChange={(v) => setTemperature(Number.isFinite(v) ? v : null)}
              />
              <NumberInput
                label="Top P"
                value={topP ?? Number.NaN}
                min={0}
                max={1}
                step={0.05}
                onChange={(v) => setTopP(Number.isFinite(v) ? v : null)}
              />
            </div>

            <div className="space-y-2">
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={skipMemory} onChange={(e) => setSkipMemory(e.target.checked)} />
                Skip memory for isolated test runs
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={saveTrajectory} onChange={(e) => setSaveTrajectory(e.target.checked)} />
                Save trajectory
              </label>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <div className="text-sm font-medium">Toolsets</div>
                <Badge tone="secondary">{enabledToolsets.length} selected</Badge>
              </div>
              <div className="space-y-2">
                {toolsets.map((toolset) => {
                  const checked = enabledToolsets.includes(toolset.name);
                  return (
                    <button
                      key={toolset.name}
                      type="button"
                      onClick={() => toggleToolset(toolset)}
                      className={cn(
                        "w-full border p-3 text-left text-sm transition",
                        checked ? "border-primary/60 bg-primary/10" : "border-border hover:bg-muted/40",
                      )}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium">{toolset.label || toolset.name}</span>
                        <input readOnly type="checkbox" checked={checked} />
                      </div>
                      <div className="mt-1 text-xs text-muted-foreground">{toolset.description}</div>
                      <div className="mt-1 text-[11px] text-muted-foreground">
                        {(toolset.tools || []).length} tools
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <div className="text-sm font-medium">Tools</div>
                <Badge tone="secondary">{enabledTools.length} selected</Badge>
              </div>
              <div className="max-h-52 space-y-1 overflow-auto border border-border p-2">
                {allTools.map((tool) => {
                  const checked = enabledTools.includes(tool);
                  const fromToolset = toolsFromSelectedToolsets.includes(tool);
                  return (
                    <label
                      key={tool}
                      className={cn(
                        "flex cursor-pointer items-center justify-between gap-2 px-2 py-1 text-xs",
                        checked ? "bg-primary/10 text-foreground" : "text-muted-foreground hover:bg-muted/40",
                      )}
                    >
                      <span className="truncate font-mono">{tool}</span>
                      <span className="flex items-center gap-2">
                        {fromToolset && <span className="text-[10px] text-muted-foreground">toolset</span>}
                        <input type="checkbox" checked={checked} onChange={() => toggleTool(tool)} />
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>
          </CardContent>
        </Card>

        <div className="flex min-h-0 flex-col gap-4">
          <Card className="min-h-0 flex-1">
            <CardHeader>
              <CardTitle>System Prompt</CardTitle>
            </CardHeader>
            <CardContent className="h-[calc(100%-64px)]">
              <textarea
                className="h-full min-h-[220px] w-full resize-none border border-border bg-background p-3 font-mono text-sm text-foreground outline-none"
                value={systemPrompt}
                onChange={(e) => setSystemPrompt(e.target.value)}
              />
            </CardContent>
          </Card>

          <Card className="min-h-0 flex-1">
            <CardHeader>
              <CardTitle>User Prompt</CardTitle>
            </CardHeader>
            <CardContent className="flex h-[calc(100%-64px)] flex-col gap-3">
              <textarea
                className="min-h-[180px] flex-1 resize-none border border-border bg-background p-3 text-sm text-foreground outline-none"
                value={userPrompt}
                onChange={(e) => setUserPrompt(e.target.value)}
                placeholder="Ask the playground agent to do something..."
              />
              <Button onClick={run} disabled={running || !userPrompt.trim() || !model} className="self-end">
                {running ? <Spinner className="mr-2 h-4 w-4" /> : <Play className="mr-2 h-4 w-4" />}
                Run
              </Button>
            </CardContent>
          </Card>
        </div>

        <Card className="min-h-0 overflow-hidden">
          <CardHeader>
            <div className="flex items-center justify-between gap-3">
              <CardTitle>Output</CardTitle>
              {result?.elapsed_ms != null && (
                <span className="text-xs text-muted-foreground">{result.elapsed_ms} ms</span>
              )}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              {(["response", "tools", "messages", "usage"] as OutputTab[]).map((name) => (
                <Button
                  key={name}
                  size="sm"
                  outlined={tab !== name}
                  onClick={() => setTab(name)}
                >
                  {name}
                </Button>
              ))}
            </div>
          </CardHeader>
          <CardContent className="h-[calc(100%-112px)] overflow-auto">
            {!result && !running && (
              <div className="flex h-full flex-col items-center justify-center text-center text-sm text-muted-foreground">
                <Wrench className="mb-2 h-6 w-6" />
                Run a prompt to inspect the response, tool calls, messages, and usage.
              </div>
            )}
            {running && <Spinner />}
            {result && tab === "response" && (
              <pre className="whitespace-pre-wrap text-sm">{result.final_response || result.error || ""}</pre>
            )}
            {result && tab === "tools" && (
              <pre className="text-xs">{jsonBlock(result.tool_calls || [])}</pre>
            )}
            {result && tab === "messages" && (
              <pre className="text-xs">{jsonBlock(result.messages || [])}</pre>
            )}
            {result && tab === "usage" && (
              <pre className="text-xs">
                {jsonBlock({
                  session_id: result.session_id,
                  ok: result.ok,
                  elapsed_ms: result.elapsed_ms,
                  usage: result.usage,
                  selected_tools: enabledTools,
                  raw_result: result.result,
                })}
              </pre>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
