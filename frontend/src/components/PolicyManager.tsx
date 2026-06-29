"use client";
import React, { useState, useEffect } from 'react';
import { ShieldAlert, Plus, Trash2, Pencil, Save, X, Ban, IndianRupee, RefreshCcw, ToggleLeft, ToggleRight } from 'lucide-react';

type Tier = {
  id: number;
  label: string;
  threshold_days: number;
  flat_fine: number;
  daily_increment: number;
  triggers_blacklist: boolean;
};

type Setting = {
  setting_key: string;
  setting_value: number;
  description?: string;
};

const emptyDraft = { label: "", threshold_days: "", flat_fine: "", daily_increment: "0", triggers_blacklist: false };

const OTP_KEYS = ["otp_new_member_email", "otp_new_member_sms"];

export default function PolicyManager({ tiers, settings, apiFetch, fetchData, showMsg, triggerBlacklistSync }: {
  tiers: Tier[];
  settings: Setting[];
  apiFetch: (path: string, init?: RequestInit) => Promise<Response>;
  fetchData: () => void;
  showMsg: (text: string, type: string) => void;
  triggerBlacklistSync: () => void;
}) {
  const [draft, setDraft] = useState(emptyDraft);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<Partial<Tier>>({});
  const [localValues, setLocalValues] = useState<Record<string, string>>({});

  useEffect(() => {
    const map: Record<string, string> = {};
    settings.filter(s => !OTP_KEYS.includes(s.setting_key)).forEach(s => {
      map[s.setting_key] = String(s.setting_value);
    });
    setLocalValues(map);
  }, [settings]);

  const sortedTiers = [...tiers].sort((a, b) => a.threshold_days - b.threshold_days);
  const otpSettings = settings
    .filter(s => OTP_KEYS.includes(s.setting_key))
    .sort((a, b) => OTP_KEYS.indexOf(a.setting_key) - OTP_KEYS.indexOf(b.setting_key));
  const generalSettings = settings.filter(s => !OTP_KEYS.includes(s.setting_key));

  const resetDraft = () => setDraft(emptyDraft);

  const handleCreateTier = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!draft.label || !draft.threshold_days || draft.flat_fine === "") {
      showMsg("Please fill in label, threshold days, and flat fine.", "error");
      return;
    }
    const res = await apiFetch("/policies/tiers", {
      method: "POST",
      body: JSON.stringify({
        label: draft.label,
        threshold_days: parseInt(draft.threshold_days),
        flat_fine: parseFloat(draft.flat_fine),
        daily_increment: parseFloat(draft.daily_increment || "0"),
        triggers_blacklist: draft.triggers_blacklist,
      }),
    });
    if (res.ok) { showMsg("New policy tier created.", "success"); resetDraft(); fetchData(); }
    else { const err = await res.json(); showMsg(err.detail || "Failed to create tier.", "error"); }
  };

  const saveEdit = async (tierId: number) => {
    const res = await apiFetch(`/policies/tiers/${tierId}`, {
      method: "PUT",
      body: JSON.stringify({
        label: editDraft.label,
        threshold_days: Number(editDraft.threshold_days),
        flat_fine: Number(editDraft.flat_fine),
        daily_increment: Number(editDraft.daily_increment),
        triggers_blacklist: !!editDraft.triggers_blacklist,
      }),
    });
    if (res.ok) { showMsg("Policy tier updated.", "success"); setEditingId(null); fetchData(); }
    else showMsg("Failed to update tier.", "error");
  };

  const deleteTier = async (tierId: number) => {
    const res = await apiFetch(`/policies/tiers/${tierId}`, { method: "DELETE" });
    if (res.status === 204) { showMsg("Policy tier removed.", "success"); fetchData(); }
    else showMsg("Failed to delete tier.", "error");
  };

  const updateSetting = async (key: string, value: string) => {
    await apiFetch(`/policies/settings/${key}`, {
      method: "PUT",
      body: JSON.stringify({ setting_value: parseFloat(value) }),
    });
    showMsg("Setting updated.", "success");
    fetchData();
  };

  const toggleOtp = async (key: string, current: number) => {
    await apiFetch(`/policies/settings/${key}`, {
      method: "PUT",
      body: JSON.stringify({ setting_value: current === 1 ? 0 : 1 }),
    });
    showMsg(`${key.replace(/_/g, ' ')} ${current === 1 ? 'disabled' : 'enabled'}.`, "success");
    fetchData();
  };

  return (
    <div className="space-y-8">
      <div className="bg-gradient-to-r from-red-600 to-rose-500 rounded-2xl p-6 text-white shadow-lg">
        <div className="flex items-center gap-3 mb-2">
          <ShieldAlert className="w-7 h-7" />
          <h2 className="text-xl font-bold">Overdue Fine &amp; Blacklist Policy</h2>
        </div>
        <p className="text-sm text-red-50 max-w-3xl">
          Define escalating tiers triggered by days overdue. Tiers apply in ascending order of threshold — only the
          highest matching tier's fine is charged. Only admins can modify these settings.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* TIER TABLE */}
        <div className="lg:col-span-2 bg-white p-6 rounded-2xl shadow-sm border border-gray-200">
          <h3 className="text-lg font-bold text-gray-800 mb-4">Configured Tiers</h3>
          <div className="overflow-x-auto rounded-xl border border-gray-200">
            <table className="min-w-full text-left text-sm border-collapse">
              <thead className="bg-slate-50 border-b">
                <tr>
                  <th className="p-3 font-bold text-gray-500">Label</th>
                  <th className="p-3 font-bold text-gray-500 text-center">Overdue &gt;= (days)</th>
                  <th className="p-3 font-bold text-gray-500 text-center">Flat Fine (Rs)</th>
                  <th className="p-3 font-bold text-gray-500 text-center">+ Per Day (Rs)</th>
                  <th className="p-3 font-bold text-gray-500 text-center">Blacklist?</th>
                  <th className="p-3 font-bold text-gray-500 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {sortedTiers.map(tier => {
                  const isEditing = editingId === tier.id;
                  return (
                    <tr key={tier.id} className={isEditing ? "bg-amber-50" : "hover:bg-gray-50"}>
                      <td className="p-3 font-semibold">{isEditing ? <input className="border rounded px-2 py-1 w-32 text-sm" value={editDraft.label as string} onChange={e => setEditDraft({ ...editDraft, label: e.target.value })} /> : tier.label}</td>
                      <td className="p-3 text-center">{isEditing ? <input type="number" className="border rounded px-2 py-1 w-20 text-center" value={editDraft.threshold_days as number} onChange={e => setEditDraft({ ...editDraft, threshold_days: Number(e.target.value) })} /> : <span className="bg-rose-50 text-rose-700 px-2 py-1 rounded font-bold">{tier.threshold_days}</span>}</td>
                      <td className="p-3 text-center">{isEditing ? <input type="number" className="border rounded px-2 py-1 w-20 text-center" value={editDraft.flat_fine as number} onChange={e => setEditDraft({ ...editDraft, flat_fine: Number(e.target.value) })} /> : `Rs ${Number(tier.flat_fine).toFixed(2)}`}</td>
                      <td className="p-3 text-center">{isEditing ? <input type="number" className="border rounded px-2 py-1 w-20 text-center" value={editDraft.daily_increment as number} onChange={e => setEditDraft({ ...editDraft, daily_increment: Number(e.target.value) })} /> : `Rs ${Number(tier.daily_increment).toFixed(2)}/day`}</td>
                      <td className="p-3 text-center">{isEditing ? <input type="checkbox" checked={!!editDraft.triggers_blacklist} onChange={e => setEditDraft({ ...editDraft, triggers_blacklist: e.target.checked })} /> : tier.triggers_blacklist ? <span className="inline-flex items-center gap-1 bg-red-600 text-white text-xs font-bold px-2 py-1 rounded"><Ban className="w-3 h-3" /> Yes</span> : <span className="text-gray-400 text-xs">No</span>}</td>
                      <td className="p-3 text-right">{isEditing ? (
                        <div className="flex justify-end gap-2">
                          <button onClick={() => saveEdit(tier.id)} className="bg-emerald-100 text-emerald-700 p-2 rounded-lg hover:bg-emerald-200"><Save className="w-4 h-4" /></button>
                          <button onClick={() => setEditingId(null)} className="bg-gray-100 text-gray-600 p-2 rounded-lg hover:bg-gray-200"><X className="w-4 h-4" /></button>
                        </div>
                      ) : (
                        <div className="flex justify-end gap-2">
                          <button onClick={() => { setEditingId(tier.id); setEditDraft({ ...tier }); }} className="bg-blue-50 text-blue-600 p-2 rounded-lg hover:bg-blue-100"><Pencil className="w-4 h-4" /></button>
                          <button onClick={() => deleteTier(tier.id)} className="bg-red-50 text-red-600 p-2 rounded-lg hover:bg-red-100"><Trash2 className="w-4 h-4" /></button>
                        </div>
                      )}</td>
                    </tr>
                  );
                })}
                {sortedTiers.length === 0 && <tr><td colSpan={6} className="p-6 text-center text-gray-400">No tiers yet. Add one below.</td></tr>}
              </tbody>
            </table>
          </div>

          <form onSubmit={handleCreateTier} className="mt-6 border-t pt-6">
            <h4 className="text-sm font-bold text-gray-700 mb-3 flex items-center gap-2"><Plus className="w-4 h-4" /> Add New Tier</h4>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 items-end">
              <input className="border p-2 rounded-lg text-sm bg-gray-50 col-span-2 md:col-span-1" placeholder="Label" value={draft.label} onChange={e => setDraft({ ...draft, label: e.target.value })} />
              <input type="number" min="1" className="border p-2 rounded-lg text-sm bg-gray-50" placeholder="Overdue >= days" value={draft.threshold_days} onChange={e => setDraft({ ...draft, threshold_days: e.target.value })} />
              <input type="number" min="0" className="border p-2 rounded-lg text-sm bg-gray-50" placeholder="Flat fine (Rs)" value={draft.flat_fine} onChange={e => setDraft({ ...draft, flat_fine: e.target.value })} />
              <input type="number" min="0" className="border p-2 rounded-lg text-sm bg-gray-50" placeholder="Rs / extra day" value={draft.daily_increment} onChange={e => setDraft({ ...draft, daily_increment: e.target.value })} />
              <label className="flex items-center gap-2 text-sm font-semibold text-gray-700"><input type="checkbox" checked={draft.triggers_blacklist} onChange={e => setDraft({ ...draft, triggers_blacklist: e.target.checked })} />Blacklist on reach</label>
            </div>
            <button type="submit" className="mt-4 bg-red-600 hover:bg-red-700 text-white font-bold px-6 py-2.5 rounded-xl text-sm">Save Tier</button>
          </form>
        </div>

        {/* SETTINGS PANEL */}
        <div className="space-y-6">
          {/* General settings */}
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-gray-200">
            <h3 className="text-lg font-bold text-gray-800 mb-4 flex items-center gap-2"><IndianRupee className="w-5 h-5 text-gray-500" /> General Settings</h3>
            <div className="space-y-4">
              {generalSettings.map(s => {
                const current = localValues[s.setting_key] ?? String(s.setting_value);
                const isDirty = current !== String(s.setting_value);
                return (
                  <div key={s.setting_key} className="pb-3 border-b last:border-b-0 last:pb-0">
                    <div className="mb-1.5">
                      <div className="font-bold text-gray-800 text-sm uppercase">{s.setting_key.replace(/_/g, ' ')}</div>
                      <div className="text-xs text-gray-500">{s.description}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="number"
                        className="border p-2 rounded-lg w-24 text-center font-bold focus:ring-2 focus:ring-red-500 outline-none"
                        value={current}
                        onChange={e => setLocalValues(prev => ({ ...prev, [s.setting_key]: e.target.value }))}
                        onKeyDown={e => { if (e.key === "Enter") updateSetting(s.setting_key, current); }}
                      />
                      <button
                        onClick={() => updateSetting(s.setting_key, current)}
                        disabled={!isDirty}
                        className={`flex items-center gap-1 px-3 py-2 rounded-lg text-xs font-bold transition-all ${isDirty ? "bg-red-600 hover:bg-red-700 text-white" : "bg-gray-100 text-gray-400 cursor-not-allowed"}`}
                      >
                        <Save className="w-3.5 h-3.5" /> Apply
                      </button>
                      {!isDirty && (
                        <span className="text-xs text-gray-400">saved</span>
                      )}
                    </div>
                  </div>
                );
              })}
              {generalSettings.length === 0 && <p className="text-sm text-gray-400">No settings configured.</p>}
            </div>
          </div>

          {/* OTP settings */}
          <div className="bg-white p-6 rounded-2xl shadow-sm border border-gray-200">
            <h3 className="text-lg font-bold text-gray-800 mb-4 flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-amber-500" /> New Member OTP
            </h3>
            <p className="text-xs text-gray-500 mb-4">When enabled, staff must verify the member's contact via OTP before registration.</p>
            <div className="space-y-3">
              {otpSettings.map(s => {
                const enabled = s.setting_value === 1;
                const label = s.setting_key === "otp_new_member_email" ? "Email OTP" : "SMS / Phone OTP";
                return (
                  <div key={s.setting_key} className="flex items-center justify-between p-3 bg-gray-50 rounded-xl border">
                    <div>
                      <div className="font-semibold text-sm text-gray-800">{label}</div>
                      <div className="text-xs text-gray-500">{s.description}</div>
                    </div>
                    <button onClick={() => toggleOtp(s.setting_key, s.setting_value)} className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${enabled ? "bg-emerald-100 text-emerald-700 hover:bg-emerald-200" : "bg-gray-200 text-gray-600 hover:bg-gray-300"}`}>
                      {enabled ? <ToggleRight className="w-4 h-4" /> : <ToggleLeft className="w-4 h-4" />}
                      {enabled ? "Enabled" : "Disabled"}
                    </button>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Blacklist sync */}
          <div className="bg-red-50 p-6 rounded-2xl border border-red-200 flex flex-col items-center justify-center text-center">
            <ShieldAlert className="w-12 h-12 text-red-600 mb-3" />
            <h3 className="text-base font-bold text-red-900 mb-1">Blacklist Synchronization</h3>
            <p className="text-xs text-red-700 mb-4">Manually re-scan all active loans and suspend any member who now qualifies.</p>
            <button onClick={triggerBlacklistSync} className="flex items-center gap-2 bg-red-600 hover:bg-red-700 text-white font-bold py-2.5 px-6 rounded-xl text-sm">
              <RefreshCcw className="w-4 h-4" /> Scan &amp; Enforce
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
