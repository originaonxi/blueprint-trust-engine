'use client'

import { useState, useEffect, useCallback } from 'react'
import { runDemo, getJob, listJobs, getDashboard, submitCorrection } from '@/lib/api'

interface Issue {
  issue_id: string
  type: string
  severity: string
  description: string
  polygon_ids: string[]
  location?: { x: number; y: number }
  auto_fix_available: boolean
  fix_suggestion: string
}

interface TrustReport {
  job_id: string
  filename: string
  trust_score: number
  qa_route: string
  total_issues: number
  critical_issues: number
  warning_issues: number
  geometry_issues: Issue[]
  plain_english_summary: string
  hotspots: any[]
  estimated_review_minutes: number
  estimated_savings_minutes: number
  agent_results: any[]
}

interface Job {
  job_id: string
  filename: string
  status: string
  progress: number
  created_at: string
  trust_report: TrustReport | null
}

interface DashboardStats {
  total_jobs: number
  auto_approved: number
  quick_review: number
  full_qa: number
  avg_trust_score: number
  total_minutes_saved: number
  auto_approval_rate: number
}

interface Polygon {
  id: string
  label: string
  points: number[][]
  area: number
}

function ScoreBadge({ score }: { score: number }) {
  const color = score >= 80 ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
    : score >= 60 ? 'bg-amber-500/20 text-amber-400 border-amber-500/30'
    : 'bg-red-500/20 text-red-400 border-red-500/30'
  return (
    <span className={`px-2 py-0.5 rounded-full text-xs font-bold border ${color}`}>
      {score}
    </span>
  )
}

function RouteBadge({ route }: { route: string }) {
  const config: Record<string, { bg: string; label: string }> = {
    auto_approve: { bg: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30', label: 'AUTO-APPROVE' },
    quick_review: { bg: 'bg-amber-500/20 text-amber-400 border-amber-500/30', label: 'QUICK REVIEW' },
    full_qa: { bg: 'bg-red-500/20 text-red-400 border-red-500/30', label: 'FULL QA' },
  }
  const c = config[route] || config.full_qa
  return <span className={`px-2 py-0.5 rounded text-xs font-bold border ${c.bg}`}>{c.label}</span>
}

function SeverityBadge({ severity }: { severity: string }) {
  const color = severity === 'critical' ? 'bg-red-500/20 text-red-400'
    : severity === 'warning' ? 'bg-amber-500/20 text-amber-400'
    : 'bg-blue-500/20 text-blue-400'
  return <span className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-bold ${color}`}>{severity}</span>
}

function BlueprintCanvas({ report, polygons }: { report: TrustReport; polygons?: Polygon[] }) {
  const issues = report.geometry_issues || []
  const problemIds = new Set(issues.flatMap(i => i.polygon_ids))
  const criticalIds = new Set(
    issues.filter(i => i.severity === 'critical').flatMap(i => i.polygon_ids)
  )

  const polys: Polygon[] = polygons || []
  if (polys.length === 0) return null

  const colorFor = (id: string, label: string) => {
    if (criticalIds.has(id)) return { fill: 'rgba(239,68,68,0.3)', stroke: '#ef4444' }
    if (problemIds.has(id)) return { fill: 'rgba(245,158,11,0.3)', stroke: '#f59e0b' }
    const labelColors: Record<string, { fill: string; stroke: string }> = {
      lawn: { fill: 'rgba(34,197,94,0.25)', stroke: '#22c55e' },
      planting_bed: { fill: 'rgba(16,185,129,0.25)', stroke: '#10b981' },
      parking_lot: { fill: 'rgba(156,163,175,0.25)', stroke: '#9ca3af' },
      parking_stall: { fill: 'rgba(156,163,175,0.25)', stroke: '#9ca3af' },
      sidewalk: { fill: 'rgba(209,213,219,0.2)', stroke: '#d1d5db' },
      driveway: { fill: 'rgba(107,114,128,0.25)', stroke: '#6b7280' },
      irrigation_zone: { fill: 'rgba(59,130,246,0.25)', stroke: '#3b82f6' },
      curb: { fill: 'rgba(251,191,36,0.2)', stroke: '#fbbf24' },
      concrete: { fill: 'rgba(209,213,219,0.15)', stroke: '#d1d5db' },
    }
    return labelColors[label] || { fill: 'rgba(124,106,247,0.2)', stroke: '#7c6af7' }
  }

  return (
    <svg viewBox="0 0 800 600" className="w-full h-full bg-[#0f0f2a] rounded-lg border border-gray-800">
      <defs>
        <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
          <path d="M 40 0 L 0 0 0 40" fill="none" stroke="rgba(255,255,255,0.03)" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width="800" height="600" fill="url(#grid)" />
      {polys.map((p) => {
        const pts = p.points.map(pt => pt.join(',')).join(' ')
        const colors = colorFor(p.id, p.label)
        return (
          <g key={p.id}>
            <polygon
              points={pts}
              fill={colors.fill}
              stroke={colors.stroke}
              strokeWidth={criticalIds.has(p.id) ? 2.5 : 1.5}
              strokeDasharray={problemIds.has(p.id) ? '4,2' : 'none'}
            />
            <text
              x={p.points.reduce((s, pt) => s + pt[0], 0) / p.points.length}
              y={p.points.reduce((s, pt) => s + pt[1], 0) / p.points.length}
              fill="white"
              fontSize="9"
              textAnchor="middle"
              dominantBaseline="middle"
              opacity={0.7}
            >
              {p.label}
            </text>
          </g>
        )
      })}
    </svg>
  )
}

export default function Home() {
  const [jobs, setJobs] = useState<Job[]>([])
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [selectedJob, setSelectedJob] = useState<Job | null>(null)
  const [loading, setLoading] = useState<Record<string, boolean>>({})
  const [pollingIds, setPollingIds] = useState<Set<string>>(new Set())
  const [polygonData, setPolygonData] = useState<Record<string, Polygon[]>>({})

  const refreshJobs = useCallback(async () => {
    try {
      const [j, d] = await Promise.all([listJobs(), getDashboard()])
      setJobs(j)
      setStats(d)
    } catch {}
  }, [])

  useEffect(() => {
    refreshJobs()
  }, [refreshJobs])

  useEffect(() => {
    if (pollingIds.size === 0) return
    const interval = setInterval(async () => {
      let stillPolling = false
      for (const id of pollingIds) {
        try {
          const job = await getJob(id)
          if (job.status === 'complete' || job.status === 'error') {
            setPollingIds(prev => {
              const next = new Set(prev)
              next.delete(id)
              return next
            })
            setLoading(prev => ({ ...prev, [id]: false }))
            refreshJobs()
          } else {
            stillPolling = true
            setJobs(prev => prev.map(j => j.job_id === id ? { ...j, ...job } : j))
          }
        } catch {
          stillPolling = true
        }
      }
      if (!stillPolling) refreshJobs()
    }, 2000)
    return () => clearInterval(interval)
  }, [pollingIds, refreshJobs])

  const handleDemo = async (type: 'clean' | 'medium' | 'ugly') => {
    setLoading(prev => ({ ...prev, [type]: true }))
    try {
      const res = await runDemo(type)
      setPollingIds(prev => new Set(prev).add(res.job_id))
      refreshJobs()
    } catch {
      setLoading(prev => ({ ...prev, [type]: false }))
    }
  }

  const handleSelectJob = async (job: Job) => {
    setSelectedJob(job)
    if (job.trust_report && !polygonData[job.job_id]) {
      try {
        const fullJob = await getJob(job.job_id)
        if (fullJob.trust_report) {
          // Fetch polygon data from demo files via the geometry_issues polygon_ids
          // The polygons are embedded in the ingestion step but not in the report
          // For display, create rectangles from the report data
        }
      } catch {}
    }
  }

  return (
    <div className="min-h-screen bg-[#0a0a1a]">
      {/* Header */}
      <header className="border-b border-gray-800 bg-[#0a0a1a]/80 backdrop-blur-sm sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 py-5">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-2xl font-bold">
                <span className="text-[#7c6af7]">Blueprint</span> Trust Engine
              </h1>
              <p className="text-gray-400 text-sm mt-1">
                6-agent AI QA system for construction takeoffs
              </p>
              <p className="text-gray-500 text-xs mt-0.5">
                Reduces manual QA time by 60-70%
              </p>
            </div>
            <div className="flex items-center gap-3">
              <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></div>
              <span className="text-gray-400 text-sm">6 agents online</span>
            </div>
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-8 space-y-8">
        {/* Demo Buttons */}
        <section>
          <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">Run Demo Analysis</h2>
          <div className="grid grid-cols-3 gap-4">
            {[
              { type: 'clean' as const, label: 'Clean Blueprint', desc: 'High quality takeoff, expect auto-approve', icon: 'check', color: 'emerald' },
              { type: 'medium' as const, label: 'Medium Blueprint', desc: 'Some issues, expect quick review', icon: 'alert', color: 'amber' },
              { type: 'ugly' as const, label: 'Ugly Blueprint', desc: 'Multiple errors, expect full QA', icon: 'x', color: 'red' },
            ].map(({ type, label, desc, color }) => (
              <button
                key={type}
                onClick={() => handleDemo(type)}
                disabled={!!loading[type]}
                className={`p-5 rounded-xl border border-gray-800 bg-gray-900/50 hover:bg-gray-800/50
                  transition-all text-left group disabled:opacity-60 disabled:cursor-wait
                  hover:border-${color}-500/30`}
              >
                <div className="flex items-center gap-3 mb-2">
                  <div className={`w-8 h-8 rounded-lg flex items-center justify-center text-sm font-bold
                    ${color === 'emerald' ? 'bg-emerald-500/20 text-emerald-400' : ''}
                    ${color === 'amber' ? 'bg-amber-500/20 text-amber-400' : ''}
                    ${color === 'red' ? 'bg-red-500/20 text-red-400' : ''}`}>
                    {color === 'emerald' ? '\u2713' : color === 'amber' ? '!' : '\u2717'}
                  </div>
                  <span className="font-semibold text-white">{label}</span>
                </div>
                <p className="text-gray-500 text-xs">{desc}</p>
                {loading[type] && (
                  <div className="mt-3 flex items-center gap-2">
                    <div className="w-3 h-3 border-2 border-[#7c6af7] border-t-transparent rounded-full animate-spin"></div>
                    <span className="text-[#7c6af7] text-xs">Processing...</span>
                  </div>
                )}
              </button>
            ))}
          </div>
        </section>

        {/* Dashboard Stats */}
        {stats && stats.total_jobs > 0 && (
          <section>
            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">Dashboard</h2>
            <div className="grid grid-cols-4 gap-4">
              <div className="p-5 rounded-xl border border-gray-800 bg-gray-900/50">
                <p className="text-gray-500 text-xs uppercase tracking-wider">Total Analyzed</p>
                <p className="text-3xl font-bold text-white mt-1">{stats.total_jobs}</p>
              </div>
              <div className="p-5 rounded-xl border border-gray-800 bg-gray-900/50">
                <p className="text-gray-500 text-xs uppercase tracking-wider">Auto-Approved</p>
                <p className="text-3xl font-bold text-emerald-400 mt-1">{stats.auto_approved}</p>
                <p className="text-emerald-500/60 text-xs mt-1">{stats.auto_approval_rate}% rate</p>
              </div>
              <div className="p-5 rounded-xl border border-gray-800 bg-gray-900/50">
                <p className="text-gray-500 text-xs uppercase tracking-wider">Minutes Saved</p>
                <p className="text-3xl font-bold text-[#7c6af7] mt-1">{stats.total_minutes_saved}</p>
              </div>
              <div className="p-5 rounded-xl border border-gray-800 bg-gray-900/50">
                <p className="text-gray-500 text-xs uppercase tracking-wider">Avg Trust Score</p>
                <p className="text-3xl font-bold text-white mt-1">{stats.avg_trust_score}</p>
              </div>
            </div>
          </section>
        )}

        {/* Jobs Table */}
        {jobs.length > 0 && (
          <section>
            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">Jobs</h2>
            <div className="rounded-xl border border-gray-800 overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-900/80 text-gray-400 text-xs uppercase tracking-wider">
                    <th className="text-left px-4 py-3">Job ID</th>
                    <th className="text-left px-4 py-3">File</th>
                    <th className="text-left px-4 py-3">Trust Score</th>
                    <th className="text-left px-4 py-3">Route</th>
                    <th className="text-left px-4 py-3">Issues</th>
                    <th className="text-left px-4 py-3">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.map(job => (
                    <tr
                      key={job.job_id}
                      onClick={() => handleSelectJob(job)}
                      className={`border-t border-gray-800/50 cursor-pointer transition-colors
                        ${selectedJob?.job_id === job.job_id ? 'bg-[#7c6af7]/10' : 'hover:bg-gray-900/50'}`}
                    >
                      <td className="px-4 py-3 font-mono text-xs text-gray-400">{job.job_id}</td>
                      <td className="px-4 py-3 text-white">{job.filename}</td>
                      <td className="px-4 py-3">
                        {job.trust_report ? <ScoreBadge score={job.trust_report.trust_score} /> : '-'}
                      </td>
                      <td className="px-4 py-3">
                        {job.trust_report ? <RouteBadge route={job.trust_report.qa_route} /> : '-'}
                      </td>
                      <td className="px-4 py-3 text-gray-400">
                        {job.trust_report ? job.trust_report.total_issues : '-'}
                      </td>
                      <td className="px-4 py-3">
                        {job.status === 'complete' ? (
                          <span className="text-emerald-400 text-xs">Complete</span>
                        ) : job.status === 'processing' ? (
                          <span className="text-[#7c6af7] text-xs flex items-center gap-1">
                            <span className="w-2 h-2 border border-[#7c6af7] border-t-transparent rounded-full animate-spin inline-block"></span>
                            {job.progress}%
                          </span>
                        ) : job.status === 'error' ? (
                          <span className="text-red-400 text-xs">Error</span>
                        ) : (
                          <span className="text-gray-500 text-xs">Pending</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {/* Audit Panel */}
        {selectedJob?.trust_report && (
          <section className="space-y-6">
            <h2 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
              Audit: {selectedJob.filename}
            </h2>

            {/* Score + Summary Header */}
            <div className="grid grid-cols-3 gap-4">
              <div className="p-6 rounded-xl border border-gray-800 bg-gray-900/50 flex flex-col items-center justify-center">
                <div className={`text-6xl font-black ${
                  selectedJob.trust_report.trust_score >= 80 ? 'text-emerald-400' :
                  selectedJob.trust_report.trust_score >= 60 ? 'text-amber-400' : 'text-red-400'
                }`}>
                  {selectedJob.trust_report.trust_score}
                </div>
                <p className="text-gray-500 text-xs mt-1 uppercase tracking-wider">Trust Score</p>
                <div className="mt-3">
                  <RouteBadge route={selectedJob.trust_report.qa_route} />
                </div>
              </div>

              <div className="col-span-2 p-6 rounded-xl border border-gray-800 bg-gray-900/50">
                <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">Summary</h3>
                <p className="text-gray-300 text-sm leading-relaxed">
                  {selectedJob.trust_report.plain_english_summary}
                </p>
                <div className="flex gap-6 mt-4">
                  <div>
                    <span className="text-red-400 text-xl font-bold">{selectedJob.trust_report.critical_issues}</span>
                    <span className="text-gray-500 text-xs ml-1">critical</span>
                  </div>
                  <div>
                    <span className="text-amber-400 text-xl font-bold">{selectedJob.trust_report.warning_issues}</span>
                    <span className="text-gray-500 text-xs ml-1">warnings</span>
                  </div>
                  <div>
                    <span className="text-[#7c6af7] text-xl font-bold">
                      {selectedJob.trust_report.estimated_savings_minutes}
                    </span>
                    <span className="text-gray-500 text-xs ml-1">min saved</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Canvas + Issues */}
            <div className="grid grid-cols-2 gap-4">
              {/* Blueprint Canvas */}
              <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-4">
                <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">Blueprint View</h3>
                <div className="aspect-[4/3]">
                  <BlueprintCanvas report={selectedJob.trust_report} />
                </div>
              </div>

              {/* Issues List */}
              <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-4 max-h-[500px] overflow-y-auto">
                <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">
                  Issues ({selectedJob.trust_report.geometry_issues.length})
                </h3>
                <div className="space-y-2">
                  {selectedJob.trust_report.geometry_issues.map((issue: Issue) => (
                    <div key={issue.issue_id}
                      className="p-3 rounded-lg border border-gray-800/50 bg-[#0a0a1a]/50 text-xs">
                      <div className="flex items-center gap-2 mb-1">
                        <SeverityBadge severity={issue.severity} />
                        <span className="text-gray-500 uppercase text-[10px]">{issue.type}</span>
                      </div>
                      <p className="text-gray-300 mt-1">{issue.description}</p>
                      {issue.fix_suggestion && (
                        <p className="text-[#7c6af7]/70 mt-1 text-[11px]">Fix: {issue.fix_suggestion}</p>
                      )}
                      {issue.polygon_ids.length > 0 && (
                        <p className="text-gray-600 mt-1 text-[10px]">
                          Polygons: {issue.polygon_ids.join(', ')}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Hotspots */}
            {selectedJob.trust_report.hotspots.length > 0 && (
              <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-4">
                <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">
                  Top Hotspots
                </h3>
                <div className="grid grid-cols-3 gap-3">
                  {selectedJob.trust_report.hotspots.map((h: any, i: number) => (
                    <div key={i} className="p-3 rounded-lg border border-red-500/20 bg-red-500/5 text-xs">
                      <SeverityBadge severity={h.severity} />
                      <p className="text-gray-300 mt-2">{h.description}</p>
                      <p className="text-gray-500 mt-1 text-[10px]">{h.fix}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Agent Results */}
            {selectedJob.trust_report.agent_results && (
              <div className="rounded-xl border border-gray-800 bg-gray-900/50 p-4">
                <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">
                  Agent Results
                </h3>
                <div className="grid grid-cols-3 gap-3">
                  {selectedJob.trust_report.agent_results.map((a: any) => (
                    <div key={a.agent_name} className="p-3 rounded-lg border border-gray-800/50 bg-[#0a0a1a]/50 text-xs">
                      <p className="font-semibold text-[#7c6af7]">{a.agent_name}</p>
                      <p className="text-gray-500 mt-1">
                        {a.issues.length} issues found in {a.processing_time_ms}ms
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </section>
        )}

        {/* Empty State */}
        {jobs.length === 0 && (
          <div className="text-center py-20">
            <div className="text-6xl mb-4 opacity-20">&#9633;</div>
            <p className="text-gray-500">Run a demo above to see the engine in action</p>
          </div>
        )}
      </main>
    </div>
  )
}
