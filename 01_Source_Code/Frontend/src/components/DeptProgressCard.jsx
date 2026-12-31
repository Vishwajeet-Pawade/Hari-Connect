import React, { useEffect, useState } from 'react';
import { API_BASE, authHeaders } from '../api';

/**
 * E3 (Citizen-facing): Plain-language department-by-department progress card.
 * Shows "X of Y departments completed" and one status chip per department.
 * Never exposes internal transfer/loop details; hidden for sensitive/identity-hiding cases.
 */
export default function DeptProgressCard({ grievanceId, sensitive = false, lang = 'en' }) {
  const [tasks, setTasks] = useState([]);

  useEffect(() => {
    if (!grievanceId || sensitive) {
      setTasks([]);
      return;
    }
    let active = true;
    fetch(`${API_BASE}/grievances/${encodeURIComponent(grievanceId)}/tasks`, {
      headers: authHeaders(),
    })
      .then((r) => (r.ok ? r.json() : { tasks: [] }))
      .then((d) => {
        if (!active) return;
        const list = Array.isArray(d?.tasks) ? d.tasks : [];
        setTasks(list);
      })
      .catch(() => {
        if (active) setTasks([]);
      });
    return () => { active = false; };
  }, [grievanceId, sensitive]);

  if (sensitive || tasks.length < 2) return null;

  const doneCount = tasks.filter((t) => String(t.status || t.readiness || '').toUpperCase() === 'DONE').length;
  const total = tasks.length;

  const heading =
    lang === 'mr'
      ? `विभागानुसार प्रगती — ${total} पैकी ${doneCount} विभाग पूर्ण`
      : lang === 'hi'
        ? `विभागवार प्रगति — ${total} में से ${doneCount} विभाग पूर्ण`
        : `Department Progress — ${doneCount} of ${total} departments completed`;

  const statusLabel = (t) => {
    const s = String(t.readiness || t.status || '').toUpperCase();
    if (s === 'DONE') return lang === 'mr' ? 'पूर्ण' : lang === 'hi' ? 'पूर्ण' : 'Completed';
    if (s === 'BLOCKED') return lang === 'mr' ? 'प्रतीक्षेत' : lang === 'hi' ? 'प्रतीक्षा में' : 'Waiting';
    return lang === 'mr' ? 'सुरू' : lang === 'hi' ? 'प्रगति पर' : 'In progress';
  };

  const chipClass = (t) => {
    const s = String(t.readiness || t.status || '').toUpperCase();
    if (s === 'DONE') return 'bg-[#E6F4EF] text-[#13805C] border-[#B7DEC9]';
    if (s === 'BLOCKED') return 'bg-[#FFF5D6] text-[#8A5A00] border-[#F4DC94]';
    return 'bg-[#E6F0FA] text-[#1D4ED8] border-[#C3D8F5]';
  };

  return (
    <div className="bg-white border border-[#DCE3E3] rounded-md p-4 space-y-2.5">
      <div className="text-xs font-bold text-[#073B3E] uppercase tracking-wider">
        {heading}
      </div>
      <div className="flex flex-wrap gap-2">
        {tasks.map((t, idx) => (
          <span
            key={t.task_id || t.id || idx}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs font-semibold ${chipClass(t)}`}
          >
            <span>{t.department_name || t.owner_dept || t.department_id}</span>
            <span className="opacity-75">·</span>
            <span>{statusLabel(t)}</span>
          </span>
        ))}
      </div>
    </div>
  );
}
