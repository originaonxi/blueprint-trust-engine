const API_BASE = '/api'

export async function runDemo(type: 'clean' | 'medium' | 'ugly') {
  const res = await fetch(`${API_BASE}/jobs/demo/${type}`, { method: 'POST' })
  return res.json()
}

export async function getJob(jobId: string) {
  const res = await fetch(`${API_BASE}/jobs/${jobId}`)
  return res.json()
}

export async function listJobs() {
  const res = await fetch(`${API_BASE}/jobs`)
  return res.json()
}

export async function getDashboard() {
  const res = await fetch(`${API_BASE}/dashboard`)
  return res.json()
}

export async function submitCorrection(data: {
  job_id: string
  polygon_id: string
  correction_type: string
  original_value: string
  corrected_value: string
  notes?: string
}) {
  const res = await fetch(`${API_BASE}/corrections`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  return res.json()
}
