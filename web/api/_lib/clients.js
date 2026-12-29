import crypto from 'node:crypto'
import { BUNDLED_DOCS } from './registry.js'

function env(name, fallback = '') {
  return (process.env[name] || fallback).trim()
}

export function getStatus() {
  const ghOwner = env('GITHUB_OWNER', '627sahilkhan-ui')
  const ghRepo = env('GITHUB_REPO', 'portfolio')
  const jiraBase = env('JIRA_BASE_URL')
  const jiraEmail = env('JIRA_EMAIL')
  const jiraToken = env('JIRA_API_TOKEN')
  const jiraProject = env('JIRA_PROJECT', 'KAN')
  const geminiKey = env('GEMINI_API_KEY')
  const writePass = env('IDA_WRITE_PASSCODE')

  return {
    github: {
      configured: Boolean(ghOwner && ghRepo),
      authenticated: Boolean(env('GITHUB_TOKEN')),
      owner: ghOwner,
      repo: ghRepo,
    },
    jira: {
      configured: Boolean(jiraBase && jiraEmail && jiraToken),
      site: jiraBase ? jiraBase.replace(/^https?:\/\//, '') : '',
      project: jiraProject,
    },
    gemini: {
      configured: Boolean(geminiKey),
      model: env('GEMINI_MODEL', 'gemini-flash-lite-latest'),
    },
    docs: {
      configured: true,
      pageCount: BUNDLED_DOCS.length,
    },
    writeProtected: true,
    writeEnabled: Boolean(writePass),
  }
}

export function verifyPasscode(provided) {
  const expected = env('IDA_WRITE_PASSCODE')
  if (!expected) return { ok: false, status: 403, error: 'Write actions are disabled (IDA_WRITE_PASSCODE is not set in Vercel).' }
  if (!provided || typeof provided !== 'string') {
    return { ok: false, status: 401, error: 'Passcode is required for write actions.' }
  }
  const a = Buffer.from(provided)
  const b = Buffer.from(expected)
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) {
    return { ok: false, status: 401, error: 'Invalid passcode.' }
  }
  return { ok: true }
}

// --- GitHub REST Client ---
function githubHeaders() {
  const token = env('GITHUB_TOKEN')
  const h = {
    Accept: 'application/vnd.github+json',
    'X-GitHub-Api-Version': '2022-11-28',
    'User-Agent': 'ida-assistant-web/1.0',
  }
  if (token) h.Authorization = `Bearer ${token}`
  return h
}

async function githubFetch(path, options = {}) {
  const base = env('GITHUB_BASE_URL', 'https://api.github.com').replace(/\/+$/, '')
  const res = await fetch(`${base}${path}`, {
    ...options,
    headers: { ...githubHeaders(), ...(options.headers || {}) },
  })
  const text = await res.text()
  let data
  try {
    data = JSON.parse(text)
  } catch {
    data = { message: text.slice(0, 300) }
  }
  if (!res.ok) {
    throw new Error(data?.message || `GitHub HTTP ${res.status}`)
  }
  return data
}

export async function getGitHubSnapshot() {
  const owner = env('GITHUB_OWNER', '627sahilkhan-ui')
  const repo = env('GITHUB_REPO', 'portfolio')
  const [meta, issuesRaw, pullsRaw, commitsRaw] = await Promise.all([
    githubFetch(`/repos/${owner}/${repo}`),
    githubFetch(`/repos/${owner}/${repo}/issues?state=all&per_page=10`),
    githubFetch(`/repos/${owner}/${repo}/pulls?state=all&per_page=10`),
    githubFetch(`/repos/${owner}/${repo}/commits?per_page=6`),
  ])

  return {
    repo: {
      name: meta.name,
      full_name: meta.full_name,
      description: meta.description,
      default_branch: meta.default_branch,
      stars: meta.stargazers_count,
      forks: meta.forks_count,
      open_issues: meta.open_issues_count,
      url: meta.html_url,
      updated_at: meta.updated_at,
    },
    issues: Array.isArray(issuesRaw)
      ? issuesRaw
          .filter((item) => !('pull_request' in item))
          .map((item) => ({
            number: item.number,
            title: item.title,
            state: item.state,
            labels: (item.labels || []).map((l) => l.name),
            author: item.user?.login,
            url: item.html_url,
            created_at: item.created_at,
          }))
      : [],
    pullRequests: Array.isArray(pullsRaw)
      ? pullsRaw.map((item) => ({
          number: item.number,
          title: item.title,
          state: item.state,
          head: item.head?.ref,
          base: item.base?.ref,
          author: item.user?.login,
          url: item.html_url,
          created_at: item.created_at,
        }))
      : [],
    commits: Array.isArray(commitsRaw)
      ? commitsRaw.map((item) => ({
          sha: item.sha,
          message: (item.commit?.message || '').split('\n')[0] || '',
          author: item.commit?.author?.name,
          date: item.commit?.author?.date,
          url: item.html_url,
        }))
      : [],
  }
}

export async function createGitHubIssue({ title, body = '', labels = [] }) {
  const owner = env('GITHUB_OWNER', '627sahilkhan-ui')
  const repo = env('GITHUB_REPO', 'portfolio')
  if (!env('GITHUB_TOKEN')) throw new Error('GITHUB_TOKEN is not configured')
  const payload = { title: title.trim(), body }
  const cleanLabels = Array.isArray(labels) ? labels.map((l) => String(l).trim()).filter(Boolean) : []
  if (cleanLabels.length) payload.labels = cleanLabels
  const d = await githubFetch(`/repos/${owner}/${repo}/issues`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
  return { number: d.number, title: d.title, state: d.state, url: d.html_url }
}

export async function commentGitHubIssue({ number, body }) {
  const owner = env('GITHUB_OWNER', '627sahilkhan-ui')
  const repo = env('GITHUB_REPO', 'portfolio')
  if (!env('GITHUB_TOKEN')) throw new Error('GITHUB_TOKEN is not configured')
  const d = await githubFetch(`/repos/${owner}/${repo}/issues/${Number(number)}/comments`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ body: body.trim() }),
  })
  return { id: d.id, issue_number: Number(number), url: d.html_url }
}

// --- JIRA REST API v3 Client ---
export function toAdf(text = '') {
  const paragraphs = text
    .split('\n')
    .filter((line) => line.trim())
    .map((line) => ({
      type: 'paragraph',
      content: [{ type: 'text', text: line }],
    }))
  return {
    type: 'doc',
    version: 1,
    content: paragraphs.length ? paragraphs : [{ type: 'paragraph', content: [] }],
  }
}

async function jiraFetch(path, options = {}) {
  const base = env('JIRA_BASE_URL').replace(/\/+$/, '')
  const email = env('JIRA_EMAIL')
  const token = env('JIRA_API_TOKEN')
  if (!base || !email || !token) {
    throw new Error('JIRA authentication not configured')
  }
  const auth = Buffer.from(`${email}:${token}`).toString('base64')
  const res = await fetch(`${base}${path}`, {
    ...options,
    headers: {
      Authorization: `Basic ${auth}`,
      Accept: 'application/json',
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  })
  const text = await res.text()
  let data
  try {
    data = JSON.parse(text)
  } catch {
    data = { message: text.slice(0, 300) }
  }
  if (!res.ok) {
    throw new Error(data?.errorMessages?.join('; ') || data?.message || `JIRA HTTP ${res.status}`)
  }
  return data
}

export async function getJiraSnapshot() {
  const base = env('JIRA_BASE_URL').replace(/\/+$/, '')
  const projectKey = env('JIRA_PROJECT', 'KAN')
  const [proj, search] = await Promise.all([
    jiraFetch(`/rest/api/3/project/${encodeURIComponent(projectKey)}`),
    jiraFetch(
      `/rest/api/3/search/jql?jql=${encodeURIComponent(`project = ${projectKey} ORDER BY updated DESC`)}&maxResults=10&fields=summary,status,issuetype,priority,assignee,updated`
    ),
  ])
  return {
    project: {
      key: proj.key,
      name: proj.name,
      project_type: proj.projectTypeKey,
      lead: proj.lead?.displayName,
      url: `${base}/browse/${proj.key}`,
    },
    issues: (search.issues || []).map((item) => ({
      key: item.key,
      summary: item.fields?.summary,
      status: item.fields?.status?.name,
      issuetype: item.fields?.issuetype?.name,
      priority: item.fields?.priority?.name,
      assignee: item.fields?.assignee?.displayName,
      updated: item.fields?.updated,
      url: `${base}/browse/${item.key}`,
    })),
  }
}

export async function createJiraIssue({ summary, description = '', project_key, issuetype = 'Task' }) {
  const base = env('JIRA_BASE_URL').replace(/\/+$/, '')
  const key = (project_key || env('JIRA_PROJECT', 'KAN')).trim()
  const d = await jiraFetch('/rest/api/3/issue', {
    method: 'POST',
    body: JSON.stringify({
      fields: {
        project: { key },
        summary: summary.trim(),
        description: toAdf(description),
        issuetype: { name: issuetype.trim() || 'Task' },
      },
    }),
  })
  return { id: d.id, key: d.key, project: key, url: d.key ? `${base}/browse/${d.key}` : null }
}

export async function addJiraComment({ issue_key, body }) {
  const base = env('JIRA_BASE_URL').replace(/\/+$/, '')
  const safeKey = encodeURIComponent(issue_key.trim())
  const d = await jiraFetch(`/rest/api/3/issue/${safeKey}/comment`, {
    method: 'POST',
    body: JSON.stringify({ body: toAdf(body.trim()) }),
  })
  return { id: d.id, issue_key: issue_key.trim(), url: `${base}/browse/${safeKey}` }
}

// --- Docs Client ---
export function searchDocs(query = '') {
  const q = query.trim().toLowerCase()
  if (!q) return []
  const hits = []
  for (const page of BUNDLED_DOCS) {
    const lines = page.content.split('\n')
    for (let i = 0; i < lines.length; i++) {
      if (lines[i].toLowerCase().includes(q)) {
        hits.push({ path: page.path, title: page.title, line: i + 1, match: lines[i].trim() })
      }
    }
  }
  return hits.slice(0, 20)
}

// --- Gemini REST Client ---
export async function callGemini(systemPrompt, userPrompt, { jsonMode = false } = {}) {
  const apiKey = env('GEMINI_API_KEY')
  if (!apiKey) return null
  const model = env('GEMINI_MODEL', 'gemini-flash-lite-latest')
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(apiKey)}`
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      systemInstruction: { parts: [{ text: systemPrompt }] },
      contents: [{ role: 'user', parts: [{ text: userPrompt }] }],
      generationConfig: {
        temperature: 0.15,
        ...(jsonMode ? { responseMimeType: 'application/json' } : {}),
      },
    }),
  })
  if (!res.ok) return null
  const data = await res.json()
  return data?.candidates?.[0]?.content?.parts?.[0]?.text || null
}

export async function readJsonBody(req) {
  if (req.body && typeof req.body === 'object') return req.body
  if (typeof req.body === 'string' && req.body.trim()) return JSON.parse(req.body)
  return await new Promise((resolve, reject) => {
    let raw = ''
    req.on('data', (chunk) => { raw += chunk })
    req.on('end', () => {
      try {
        resolve(raw ? JSON.parse(raw) : {})
      } catch (err) {
        reject(err)
      }
    })
    req.on('error', reject)
  })
}
