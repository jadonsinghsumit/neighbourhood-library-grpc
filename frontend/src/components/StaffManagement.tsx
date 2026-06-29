"use client";
import React, { useEffect, useState } from "react";
import { Users, Plus, Pencil, Trash2, Save, X, ShieldCheck, UserCheck } from "lucide-react";
import { useAuth } from "../contexts/AuthContext";

type StaffUser = {
  id: number;
  username: string;
  role: "admin" | "staff";
  is_active: boolean;
  created_at: string;
};

const emptyForm = { username: "", password: "", role: "staff" as "admin" | "staff" };

export default function StaffManagement({ showMsg }: { showMsg: (text: string, type: string) => void }) {
  const { apiFetch } = useAuth();
  const [staffList, setStaffList] = useState<StaffUser[]>([]);
  const [form, setForm] = useState(emptyForm);
  const [editId, setEditId] = useState<number | null>(null);
  const [editDraft, setEditDraft] = useState<{ password: string; role: "admin" | "staff"; is_active: boolean }>({
    password: "",
    role: "staff",
    is_active: true,
  });

  const fetchStaff = async () => {
    const res = await apiFetch("/staff/");
    if (res.ok) setStaffList(await res.json());
  };

  useEffect(() => { fetchStaff(); }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await apiFetch("/staff/", {
      method: "POST",
      body: JSON.stringify(form),
    });
    if (res.ok) {
      showMsg(`Staff member '${form.username}' created successfully.`, "success");
      setForm(emptyForm);
      fetchStaff();
    } else {
      const err = await res.json();
      showMsg(err.detail || "Failed to create staff user.", "error");
    }
  };

  const startEdit = (u: StaffUser) => {
    setEditId(u.id);
    setEditDraft({ password: "", role: u.role, is_active: u.is_active });
  };

  const saveEdit = async (userId: number) => {
    const payload: any = { role: editDraft.role, is_active: editDraft.is_active };
    if (editDraft.password) payload.password = editDraft.password;
    const res = await apiFetch(`/staff/${userId}`, { method: "PUT", body: JSON.stringify(payload) });
    if (res.ok) {
      showMsg("Staff member updated.", "success");
      setEditId(null);
      fetchStaff();
    } else {
      showMsg("Failed to update staff member.", "error");
    }
  };

  const deleteUser = async (userId: number, username: string) => {
    if (!confirm(`Remove staff member '${username}'? This cannot be undone.`)) return;
    const res = await apiFetch(`/staff/${userId}`, { method: "DELETE" });
    if (res.status === 204) {
      showMsg(`Staff member '${username}' removed.`, "success");
      fetchStaff();
    } else {
      showMsg("Failed to remove staff member.", "error");
    }
  };

  return (
    <div className="space-y-8">
      <div className="bg-gradient-to-r from-violet-700 to-purple-600 rounded-2xl p-6 text-white shadow-lg">
        <div className="flex items-center gap-3 mb-2">
          <ShieldCheck className="w-7 h-7" />
          <h2 className="text-xl font-bold">Staff User Management</h2>
        </div>
        <p className="text-sm text-violet-100 max-w-2xl">
          Create and manage staff accounts. Only admins can access this tab. Assign roles to control which
          features each user can access.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        {/* Add new staff */}
        <div className="bg-white p-6 rounded-2xl shadow-sm border border-gray-200">
          <h3 className="text-lg font-bold text-gray-800 mb-4 flex items-center gap-2">
            <Plus className="w-5 h-5 text-violet-600" /> Add Staff Member
          </h3>
          <form onSubmit={handleCreate} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase">Username</label>
              <input
                className="w-full p-2.5 border rounded-xl bg-gray-50 text-sm focus:ring-2 focus:ring-violet-500 outline-none"
                placeholder="e.g. jane_staff"
                required
                minLength={3}
                value={form.username}
                onChange={e => setForm({ ...form, username: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase">Password</label>
              <input
                type="password"
                className="w-full p-2.5 border rounded-xl bg-gray-50 text-sm focus:ring-2 focus:ring-violet-500 outline-none"
                placeholder="Min 6 characters"
                required
                minLength={6}
                value={form.password}
                onChange={e => setForm({ ...form, password: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 mb-1 uppercase">Role</label>
              <select
                className="w-full p-2.5 border rounded-xl bg-gray-50 text-sm font-semibold focus:ring-2 focus:ring-violet-500 outline-none"
                value={form.role}
                onChange={e => setForm({ ...form, role: e.target.value as "admin" | "staff" })}
              >
                <option value="staff">Staff</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <button
              type="submit"
              className="w-full bg-violet-600 hover:bg-violet-700 text-white py-2.5 rounded-xl font-bold text-sm shadow-sm transition-all"
            >
              Create Account
            </button>
          </form>
        </div>

        {/* Staff list */}
        <div className="lg:col-span-2 bg-white p-6 rounded-2xl shadow-sm border border-gray-200">
          <h3 className="text-lg font-bold text-gray-800 mb-4 flex items-center gap-2">
            <Users className="w-5 h-5 text-gray-500" /> Existing Staff ({staffList.length})
          </h3>
          <div className="overflow-x-auto rounded-xl border border-gray-200">
            <table className="min-w-full text-sm border-collapse">
              <thead className="bg-slate-50 border-b">
                <tr>
                  <th className="p-3 font-bold text-gray-500 text-left">Username</th>
                  <th className="p-3 font-bold text-gray-500 text-center">Role</th>
                  <th className="p-3 font-bold text-gray-500 text-center">Status</th>
                  <th className="p-3 font-bold text-gray-500 text-center">Created</th>
                  <th className="p-3 font-bold text-gray-500 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {staffList.map(u => {
                  const isEditing = editId === u.id;
                  return (
                    <tr key={u.id} className={isEditing ? "bg-violet-50" : "hover:bg-gray-50"}>
                      <td className="p-3 font-semibold flex items-center gap-2">
                        <UserCheck className="w-4 h-4 text-gray-400" /> {u.username}
                      </td>
                      <td className="p-3 text-center">
                        {isEditing ? (
                          <select
                            className="border rounded px-2 py-1 text-xs font-semibold"
                            value={editDraft.role}
                            onChange={e => setEditDraft({ ...editDraft, role: e.target.value as "admin" | "staff" })}
                          >
                            <option value="staff">Staff</option>
                            <option value="admin">Admin</option>
                          </select>
                        ) : (
                          <span className={`px-2 py-1 rounded text-xs font-bold ${u.role === "admin" ? "bg-violet-100 text-violet-700" : "bg-blue-100 text-blue-700"}`}>
                            {u.role}
                          </span>
                        )}
                      </td>
                      <td className="p-3 text-center">
                        {isEditing ? (
                          <label className="flex items-center justify-center gap-1 text-xs font-semibold">
                            <input
                              type="checkbox"
                              checked={editDraft.is_active}
                              onChange={e => setEditDraft({ ...editDraft, is_active: e.target.checked })}
                            />
                            Active
                          </label>
                        ) : (
                          <span className={`px-2 py-1 rounded text-xs font-bold ${u.is_active ? "bg-emerald-100 text-emerald-700" : "bg-red-100 text-red-700"}`}>
                            {u.is_active ? "Active" : "Inactive"}
                          </span>
                        )}
                      </td>
                      <td className="p-3 text-center text-xs text-gray-500">
                        {new Date(u.created_at).toLocaleDateString()}
                      </td>
                      <td className="p-3 text-right">
                        {isEditing ? (
                          <div className="space-y-1">
                            <input
                              type="password"
                              className="w-full border rounded px-2 py-1 text-xs mb-1"
                              placeholder="New password (optional)"
                              value={editDraft.password}
                              onChange={e => setEditDraft({ ...editDraft, password: e.target.value })}
                            />
                            <div className="flex justify-end gap-2">
                              <button onClick={() => saveEdit(u.id)} className="bg-emerald-100 text-emerald-700 p-1.5 rounded-lg hover:bg-emerald-200"><Save className="w-3.5 h-3.5" /></button>
                              <button onClick={() => setEditId(null)} className="bg-gray-100 text-gray-600 p-1.5 rounded-lg hover:bg-gray-200"><X className="w-3.5 h-3.5" /></button>
                            </div>
                          </div>
                        ) : (
                          <div className="flex justify-end gap-2">
                            <button onClick={() => startEdit(u)} className="bg-blue-50 text-blue-600 p-1.5 rounded-lg hover:bg-blue-100"><Pencil className="w-3.5 h-3.5" /></button>
                            <button onClick={() => deleteUser(u.id, u.username)} className="bg-red-50 text-red-600 p-1.5 rounded-lg hover:bg-red-100"><Trash2 className="w-3.5 h-3.5" /></button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
                {staffList.length === 0 && (
                  <tr><td colSpan={5} className="p-6 text-center text-gray-400 text-sm">No staff users found.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
