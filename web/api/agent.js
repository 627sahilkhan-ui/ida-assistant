import {
  callGemini,
  getGitHubSnapshot,
  getJiraSnapshot,
  readJsonBody,
  searchDocs,
} from './_lib/clients.js'
import { BUNDLED_DOCS } from './_lib/registry.js'

function planHeuristic(task) {
  const lower = task.toLowerCase()
  const plan = []
  if (/github|repo|commit|issue|pr|pull request|portfolio/.test(lower)) {
    plan.push({ step: plan.length + 1, tool: 'github_snapshot', server: 'github', title: 'Inspect GitHub repository, commits, issues & PRs' })
  }
  if (/jira|ticket|kan|sprint|task|backlog|board/.test(lower)) {
    plan.push({ step: plan.length + 1, tool: 'jira_snapshot', server: 'jira', title: 'Inspect JIRA project & issues' })
  }
  if (/doc|architecture|mcp|langgraph|security|guardrail|api|endpoint|guide/.test(lower)) {
    plan.push({ step: plan.length + 1, tool: 'docs_search', server: 'docs', title: 'Search bundled documentation' })
  }
  if (!plan.length) {
    plan.push({ step: 1, tool: 'github_snapshot', server: 'github', title: 'Inspect GitHub repository snapshot' })
    plan.push({ step: 2, tool: 'docs_search', server: 'docs', title: 'Search project documentation' })
  }
  return plan
}

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' })
  let body
  try {
    body = await readJsonBody(req)
  } catch {
    return res.status(400).json({ error: 'Invalid JSON body' })
  }

  const task = String(body?.task || '').trim()
  if (!task) return res.status(400).json({ error: 'Task prompt is required' })

  let plan = planHeuristic(task)
  let backend = 'heuristic'

  // Optional Gemini planning step (fast fallback to heuristic on error/no key)
  const llmPlanRaw = await callGemini(
    'You are the TaskPlanner for IDA Assistant. Choose which read-only tools to invoke. Allowed tools: "github_snapshot" (GitHub repo/commits/issues/PRs), "jira_snapshot" (JIRA project & tickets), "docs_search" (IDA documentation). Return strict JSON: {"steps":[{"tool":"...","server":"github|jira|docs","title":"...","query":"optional doc keyword"}]}',
    `Task: ${task}`,
    { jsonMode: true }
  )
  if (llmPlanRaw) {
    try {
      const parsed = JSON.parse(llmPlanRaw)
      const valid = (parsed?.steps || []).filter((s) =>
        ['github_snapshot', 'jira_snapshot', 'docs_search'].includes(s?.tool)
      )
      if (valid.length) {
        plan = valid.slice(0, 4).map((s, idx) => ({
          step: idx + 1,
          tool: s.tool,
          server: s.server || s.tool.split('_')[0],
          title: String(s.title || s.tool),
          query: s.query ? String(s.query) : undefined,
        }))
        backend = 'gemini'
      }
    } catch {
      // fall through cleanly to heuristic plan
    }
  }

  const trace = []
  for (const step of plan) {
    const t0 = Date.now()
    try {
      if (step.tool === 'github_snapshot') {
        const data = await getGitHubSnapshot()
        trace.push({ ...step, ok: true, durationMs: Date.now() - t0, data })
      } else if (step.tool === 'jira_snapshot') {
        const data = await getJiraSnapshot()
        trace.push({ ...step, ok: true, durationMs: Date.now() - t0, data })
      } else if (step.tool === 'docs_search') {
        const q = step.query || (task.toLowerCase().includes('mcp') ? 'MCP' : task.toLowerCase().includes('api') ? 'api' : 'security')
        const matches = searchDocs(q)
        trace.push({ ...step, ok: true, durationMs: Date.now() - t0, data: { query: q, matches, pages: matches.length ? undefined : BUNDLED_DOCS.map((p) => p.name) } })
      }
    } catch (err) {
      trace.push({ ...step, ok: false, durationMs: Date.now() - t0, error: err.message || 'Tool execution failed' })
    }
  }

  let summary = await callGemini(
    'You are the Intelligent Development Assistant. Summarize the live tool results clearly and concisely in Markdown using ONLY the provided data. Mention any errors honestly.',
    `Task: ${task}\n\nTool Results:\n${JSON.stringify(trace).slice(0, 10000)}`
  )
  if (summary) {
    backend = 'gemini'
  } else {
    summary = trace
      .map((item) => {
        if (!item.ok) return `### ${item.step}. ${item.title}\n- Error: ${item.error}`
        if (item.tool === 'github_snapshot') {
          const r = item.data.repo
          const commits = item.data.commits.slice(0, 3).map((c) => `  - \`${c.sha.slice(0, 7)}\` ${c.message}`).join('\n')
          return `### ${item.step}. ${item.title}\n- Repo: **${r.full_name}** (${r.default_branch}, ${r.stars} stars, ${item.data.issues.length} issues, ${item.data.pullRequests.length} PRs)\n${commits}`
        }
        if (item.tool === 'jira_snapshot') {
          const issues = item.data.issues.slice(0, 4).map((i) => `  - **${i.key}**: ${i.summary} (${i.status})`).join('\n')
          return `### ${item.step}. ${item.title}\n- Project: **${item.data.project.name}** (\`${item.data.project.key}\`)\n${issues || '  - No issues'}`
        }
        return `### ${item.step}. ${item.title}\n- Query \`${item.data.query}\` matched **${item.data.matches.length}** documentation line(s).`
      })
      .join('\n\n')
  }

  res.status(200).json({ task, backend, plan, trace, summary })
}
