"use client";
import React, { useState, useEffect } from 'react';
import Image from 'next/image';
import BorrowDesk from '../components/BorrowDesk';
import PolicyManager from '../components/PolicyManager';
import StaffManagement from '../components/StaffManagement';
import LoginScreen from '../components/LoginScreen';
import { useAuth } from '../contexts/AuthContext';
import { logger } from '../lib/logger';
import {
  Users, Library, BookOpen, PlusCircle, MinusCircle, CheckCircle, Search,
  Hash, User, FileText, ShieldAlert, ShieldCheck, LogOut, Send, RefreshCcw, X,
  Pencil, Trash2, Save, UserX, LayoutDashboard, AlertTriangle, Clock,
} from 'lucide-react';

type TabType = "OVERVIEW" | "MEMBERS" | "STOCKS" | "BORROW" | "ADMIN" | "ADD_BOOK" | "STAFF_MGMT";

const COUNTRY_CODES = [
  { code: "+91",  name: "India",       flag: "🇮🇳" },
  { code: "+1",   name: "USA/Canada",  flag: "🇺🇸" },
  { code: "+44",  name: "UK",          flag: "🇬🇧" },
  { code: "+61",  name: "Australia",   flag: "🇦🇺" },
  { code: "+971", name: "UAE",         flag: "🇦🇪" },
  { code: "+65",  name: "Singapore",   flag: "🇸🇬" },
  { code: "+60",  name: "Malaysia",    flag: "🇲🇾" },
  { code: "+94",  name: "Sri Lanka",   flag: "🇱🇰" },
  { code: "+977", name: "Nepal",       flag: "🇳🇵" },
  { code: "+880", name: "Bangladesh",  flag: "🇧🇩" },
  { code: "+92",  name: "Pakistan",    flag: "🇵🇰" },
  { code: "+81",  name: "Japan",       flag: "🇯🇵" },
  { code: "+86",  name: "China",       flag: "🇨🇳" },
  { code: "+49",  name: "Germany",     flag: "🇩🇪" },
  { code: "+33",  name: "France",      flag: "🇫🇷" },
];

const isValidEmail = (e: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e.trim());
const isValidLocalPhone = (p: string) => /^\d{7,12}$/.test(p.trim());

export default function LibraryDashboard() {
  const { user } = useAuth();
  const [mounted, setMounted] = useState(false);
  useEffect(() => { setMounted(true); }, []);

  if (!mounted) return null;
  if (!user) return <LoginScreen />;
  return <Dashboard />;
}

function Dashboard() {
  const { user, logout, apiFetch } = useAuth();
  const isAdmin = user!.role === "admin";

  // ── State ─────────────────────────────────────────────────────────────────
  const [activeTab, setActiveTab] = useState<TabType>("OVERVIEW");

  const [rawBooks, setRawBooks] = useState<any[]>([]);
  const [groupedInventory, setGroupedInventory] = useState<any[]>([]);
  const [members, setMembers] = useState<any[]>([]);
  const [activeLoans, setActiveLoans] = useState<any[]>([]);
  const [policyTiers, setPolicyTiers] = useState<any[]>([]);
  const [policySettings, setPolicySettings] = useState<any[]>([]);

  const [returnSearchQuery, setReturnSearchQuery] = useState("");
  const [selectedReturnMember, setSelectedMemberForReturn] = useState<any | null>(null);
  const [memberLoans, setMemberLoans] = useState<any[]>([]);
  const [returnQty, setReturnQty] = useState<Record<string, number>>({});

  const [loanSearch, setLoanSearch] = useState("");
  const [loanTimeFilter, setLoanTimeFilter] = useState("ALL");

  const [isbnExistsMsg, setIsbnExistsMsg] = useState("");
  const [message, setMessage] = useState({ text: "", type: "" });

  const [bookForm, setBookForm] = useState({ title: "", author: "", isbn: "", quantity: 1 });
  const [memberForm, setMemberForm] = useState({ name: "", email: "", phone: "", email_otp: "", phone_otp: "" });

  // Admin book edit state
  const [editingIsbn, setEditingIsbn] = useState<string | null>(null);
  const [editBookForm, setEditBookForm] = useState({ title: "", author: "", new_isbn: "", new_total_quantity: 1 });
  const [editBookLoading, setEditBookLoading] = useState(false);

  // Delete member pane state
  const [deleteMemberSearch, setDeleteMemberSearch] = useState("");
  const [deleteMemberTarget, setDeleteMemberTarget] = useState<any | null>(null);

  // Contact update state
  const [contactSearch, setContactSearch] = useState("");
  const [contactMember, setContactMember] = useState<any | null>(null);
  const [contactForm, setContactForm] = useState({ new_email: "", new_phone: "", otp_code: "" });
  const [contactOtpSent, setContactOtpSent] = useState(false);
  const [contactOtpLoading, setContactOtpLoading] = useState(false);

  // Pre-verify OTP for new member registration
  const [emailOtpSent, setEmailOtpSent] = useState(false);
  const [smsOtpSent, setSmsOtpSent] = useState(false);
  const [emailOtpLoading, setEmailOtpLoading] = useState(false);
  const [smsOtpLoading, setSmsOtpLoading] = useState(false);
  const [emailVerifyLoading, setEmailVerifyLoading] = useState(false);
  const [smsVerifyLoading, setSmsVerifyLoading] = useState(false);
  const [emailDevOtp, setEmailDevOtp] = useState("");
  const [smsDevOtp, setSmsDevOtp] = useState("");
  const [contactDevOtp, setContactDevOtp] = useState("");
  const [regPhoneCode, setRegPhoneCode] = useState("+91");
  const [contactPhoneCode, setContactPhoneCode] = useState("+91");
  const [emailVerified, setEmailVerified] = useState(false);
  const [phoneVerified, setPhoneVerified] = useState(false);
  const [contactVerified, setContactVerified] = useState(false);

  const showMsg = (text: string, type: string) => {
    setMessage({ text, type });
    setTimeout(() => setMessage({ text: "", type: "" }), 5000);
  };

  // ── Data fetching ─────────────────────────────────────────────────────────
  const fetchData = async () => {
    try {
      const [bRes, invRes, mRes, loanRes, tierRes, settingRes] = await Promise.all([
        apiFetch("/books/"),
        apiFetch("/books/inventory/grouped"),
        apiFetch("/members/"),
        apiFetch("/loans/active"),
        apiFetch("/policies/tiers"),
        apiFetch("/policies/settings"),
      ]);
      if (bRes.ok) setRawBooks(await bRes.json());
      if (invRes.ok) setGroupedInventory(await invRes.json());
      if (mRes.ok) setMembers(await mRes.json());
      if (loanRes.ok) setActiveLoans(await loanRes.json());
      if (tierRes.ok) setPolicyTiers(await tierRes.json());
      if (settingRes.ok) setPolicySettings(await settingRes.json());
    } catch {
      showMsg("Backend connection failed.", "error");
    }
  };

  useEffect(() => { fetchData(); }, []);

  const fetchMemberHistory = async (memberId: number) => {
    const res = await apiFetch(`/loans/active/member/${memberId}`);
    if (res.ok) setMemberLoans(await res.json());
  };

  // ── Helpers ───────────────────────────────────────────────────────────────
  const calculateRemainingDays = (dueDateStr: string) => {
    const due = new Date(dueDateStr);
    const now = new Date();
    due.setHours(0, 0, 0, 0);
    now.setHours(0, 0, 0, 0);
    return Math.ceil((due.getTime() - now.getTime()) / (1000 * 60 * 60 * 24));
  };

  const calculateFine = (daysOverdue: number): number => {
    if (daysOverdue <= 0 || policyTiers.length === 0) return 0;
    const tier = [...policyTiers]
      .filter((t: any) => Number(t.threshold_days) <= daysOverdue)
      .sort((a: any, b: any) => b.threshold_days - a.threshold_days)[0];
    if (!tier) return 0;
    return Number(tier.flat_fine) + (daysOverdue - Number(tier.threshold_days)) * Number(tier.daily_increment);
  };

  // ── Handlers ──────────────────────────────────────────────────────────────
  const handleReturn = async (bookId: number) => {
    logger.info(`[UI] Return book — book_id=${bookId}`);
    const res = await apiFetch("/loans/return", {
      method: "POST",
      body: JSON.stringify({ book_id: bookId }),
    });
    if (res.ok) {
      const data = await res.json();
      const fineMsg = data.fine_incurred > 0 ? `Late fine assessed: Rs ${data.fine_incurred.toFixed(2)}.` : "No fine due.";
      const blacklistMsg = data.member_blacklisted ? " Member has been suspended for severe overdue." : "";
      if (data.fine_incurred > 0) logger.warn(`[UI] Fine incurred on return: ₹${data.fine_incurred.toFixed(2)} book_id=${bookId}`);
      if (data.member_blacklisted) logger.warn(`[UI] Member blacklisted on return: book_id=${bookId}`);
      logger.info(`[UI] Return success — book_id=${bookId} fine=₹${data.fine_incurred?.toFixed(2)}`);
      showMsg(`Book returned. ${fineMsg}${blacklistMsg}`, data.member_blacklisted ? "error" : "success");
      fetchData();
      if (selectedReturnMember) fetchMemberHistory(selectedReturnMember.id);
    } else {
      const err = await res.json().catch(() => ({}));
      logger.error(`[UI] Return FAILED — book_id=${bookId} detail='${err.detail || "unknown"}'`);
      showMsg("Error processing return.", "error");
    }
  };

  const handleReturnGroup = async (groupKey: string, loans: any[], qty: number) => {
    const toReturn = loans.slice(0, qty);
    let totalFine = 0;
    let anyBlacklisted = false;
    for (const loan of toReturn) {
      const res = await apiFetch("/loans/return", {
        method: "POST",
        body: JSON.stringify({ book_id: loan.book_id }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        showMsg(`Error returning "${loan.book.title}": ${err.detail || "Unknown error"}`, "error");
        fetchData();
        if (selectedReturnMember) fetchMemberHistory(selectedReturnMember.id);
        return;
      }
      const data = await res.json();
      totalFine += data.fine_incurred || 0;
      if (data.member_blacklisted) anyBlacklisted = true;
    }
    const countLabel = qty > 1 ? `${qty} books` : "Book";
    const fineMsg = totalFine > 0 ? ` Fine: ₹${totalFine.toFixed(2)}.` : " No fine due.";
    const blacklistMsg = anyBlacklisted ? " Member has been suspended." : "";
    showMsg(`${countLabel} returned.${fineMsg}${blacklistMsg}`, anyBlacklisted ? "error" : "success");
    setReturnQty(prev => { const next = { ...prev }; delete next[groupKey]; return next; });
    fetchData();
    if (selectedReturnMember) fetchMemberHistory(selectedReturnMember.id);
  };

  const triggerBlacklistSync = async () => {
    const res = await apiFetch("/admin/sync-blacklist", { method: "POST" });
    if (res.ok) {
      showMsg((await res.json()).message, "success");
      fetchData();
    }
  };

  const handleCreateMember = async (e: React.FormEvent) => {
    e.preventDefault();
    const fullPhone = memberForm.phone ? regPhoneCode + memberForm.phone : undefined;
    logger.info(`[UI] Register member — name='${memberForm.name}' email='${memberForm.email}' phone='${fullPhone || "none"}'`);
    const res = await apiFetch("/members/", {
      method: "POST",
      body: JSON.stringify({
        name: memberForm.name,
        email: memberForm.email,
        phone: fullPhone,
        email_otp: memberForm.email_otp || undefined,
        phone_otp: memberForm.phone_otp || undefined,
      }),
    });
    if (res.ok) {
      const data = await res.json();
      logger.info(`[UI] Member registered — code=${data.member_code} name='${data.name}'`);
      showMsg(`Member registered! Assigned ID: ${data.member_code}`, "success");
      setMemberForm({ name: "", email: "", phone: "", email_otp: "", phone_otp: "" });
      setEmailOtpSent(false); setSmsOtpSent(false);
      setEmailVerified(false); setPhoneVerified(false); setEmailDevOtp(""); setSmsDevOtp("");
      fetchData();
    } else {
      const err = await res.json();
      logger.warn(`[UI] Member registration FAILED — '${memberForm.email}' reason='${err.detail || "unknown"}'`);
      showMsg(err.detail || "Failed to register member.", "error");
    }
  };

  const handleSendPreVerify = async (purpose: "verify_email" | "verify_phone") => {
    const contact = purpose === "verify_email" ? memberForm.email : regPhoneCode + memberForm.phone;
    logger.info(`[UI] Send pre-verify OTP — purpose='${purpose}' contact='${contact}'`);
    if (purpose === "verify_email") setEmailOtpLoading(true); else setSmsOtpLoading(true);
    try {
      const res = await apiFetch("/members/pre-verify", {
        method: "POST",
        body: JSON.stringify({ contact, purpose }),
      });
      if (purpose === "verify_email") setEmailOtpLoading(false); else setSmsOtpLoading(false);
      if (res.ok) {
        const data = await res.json();
        if (data.delivered) {
          logger.info(`[UI] OTP delivered — purpose='${purpose}' contact='${contact}'`);
        } else {
          logger.warn(`[UI] OTP dev-mode — no delivery channel configured for '${purpose}'`);
        }
        if (purpose === "verify_email") {
          setEmailOtpSent(true);
          setEmailDevOtp(data.dev_otp || "");
        } else {
          setSmsOtpSent(true);
          setSmsDevOtp(data.dev_otp || "");
        }
      } else {
        const err = await res.json().catch(() => ({}));
        logger.error(`[UI] Pre-verify OTP FAILED — purpose='${purpose}' contact='${contact}' detail='${err.detail || "unknown"}'`);
        showMsg(err.detail || "Failed to send OTP.", "error");
      }
    } catch {
      if (purpose === "verify_email") setEmailOtpLoading(false); else setSmsOtpLoading(false);
      logger.error(`[UI] Pre-verify OTP network error — purpose='${purpose}' contact='${contact}'`);
      showMsg("Could not reach the server. Check that the backend is running.", "error");
    }
  };

  const handleVerifyEmailOtp = async () => {
    if (memberForm.email_otp.length !== 6) return;
    setEmailVerifyLoading(true);
    try {
      const res = await apiFetch("/members/pre-verify/check", {
        method: "POST",
        body: JSON.stringify({ contact: memberForm.email, purpose: "verify_email", otp_code: memberForm.email_otp }),
      });
      setEmailVerifyLoading(false);
      if (res.ok) {
        setEmailVerified(true);
      } else {
        const err = await res.json().catch(() => ({}));
        showMsg(err.detail || "Invalid or expired OTP.", "error");
      }
    } catch {
      setEmailVerifyLoading(false);
      showMsg("Could not reach the server. Check that the backend is running.", "error");
    }
  };

  const handleVerifySmsOtp = async () => {
    if (memberForm.phone_otp.length !== 6) return;
    setSmsVerifyLoading(true);
    try {
      const res = await apiFetch("/members/pre-verify/check", {
        method: "POST",
        body: JSON.stringify({ contact: regPhoneCode + memberForm.phone, purpose: "verify_phone", otp_code: memberForm.phone_otp }),
      });
      setSmsVerifyLoading(false);
      if (res.ok) {
        setPhoneVerified(true);
      } else {
        const err = await res.json().catch(() => ({}));
        showMsg(err.detail || "Invalid or expired OTP.", "error");
      }
    } catch {
      setSmsVerifyLoading(false);
      showMsg("Could not reach the server. Check that the backend is running.", "error");
    }
  };

  const handleIsbnLookup = async (isbnVal: string) => {
    setBookForm(prev => ({ ...prev, isbn: isbnVal }));
    const cleanIsbn = isbnVal.trim().toUpperCase();
    if (cleanIsbn.length >= 5) {
      try {
        const res = await apiFetch(`/books/by-isbn/${cleanIsbn}`);
        if (res.ok) {
          const matchedBook = await res.json();
          if (matchedBook) {
            setBookForm(prev => ({ ...prev, title: matchedBook.title, author: matchedBook.author }));
            setIsbnExistsMsg("Existing catalog entry found — details auto-filled.");
          } else {
            setIsbnExistsMsg("");
          }
        }
      } catch { /* ignore */ }
    } else {
      setIsbnExistsMsg("");
    }
  };

  const handleCreateBook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (bookForm.quantity < 1) return showMsg("Please enter a valid quantity of 1 or more.", "error");
    logger.info(`[UI] Add book — title='${bookForm.title}' isbn='${bookForm.isbn}' qty=${bookForm.quantity}`);
    const res = await apiFetch("/books/", { method: "POST", body: JSON.stringify(bookForm) });
    if (res.ok) {
      logger.info(`[UI] Book added — title='${bookForm.title}' isbn='${bookForm.isbn}'`);
      showMsg(`Catalog updated! Added ${bookForm.quantity} cop(ies).`, "success");
      setBookForm({ title: "", author: "", isbn: "", quantity: 1 });
      setIsbnExistsMsg("");
      fetchData();
    } else {
      const err = await res.json().catch(() => ({}));
      logger.error(`[UI] Add book FAILED — isbn='${bookForm.isbn}' detail='${err.detail || "unknown"}'`);
      showMsg("Failed to update inventory.", "error");
    }
  };

  const handleEditBookOpen = (item: any) => {
    setEditingIsbn(item.isbn);
    setEditBookForm({
      title: item.title,
      author: item.author,
      new_isbn: item.isbn,
      new_total_quantity: item.total_copies,
    });
  };

  const handleUpdateBook = async () => {
    if (!editingIsbn) return;
    const loaned = groupedInventory.find(i => i.isbn === editingIsbn)?.total_copies
      - (groupedInventory.find(i => i.isbn === editingIsbn)?.available_copies ?? 0);
    if (editBookForm.new_total_quantity < (loaned ?? 0)) {
      showMsg(`Cannot reduce below ${loaned} — copies currently on loan.`, "error");
      return;
    }
    setEditBookLoading(true);
    logger.info(`[UI] Admin update book isbn='${editingIsbn}' new_total=${editBookForm.new_total_quantity}`);
    const res = await apiFetch(`/books/by-isbn/${encodeURIComponent(editingIsbn)}`, {
      method: "PUT",
      body: JSON.stringify({
        title: editBookForm.title,
        author: editBookForm.author,
        new_isbn: editBookForm.new_isbn !== editingIsbn ? editBookForm.new_isbn : undefined,
        new_total_quantity: editBookForm.new_total_quantity,
      }),
    });
    setEditBookLoading(false);
    if (res.ok) {
      logger.info(`[UI] Book updated — isbn='${editingIsbn}'`);
      showMsg("Book updated successfully.", "success");
      setEditingIsbn(null);
      fetchData();
    } else {
      const err = await res.json().catch(() => ({}));
      logger.error(`[UI] Book update FAILED — isbn='${editingIsbn}' detail='${err.detail || "unknown"}'`);
      showMsg(err.detail || "Failed to update book.", "error");
    }
  };

  const handleDeleteBook = async (isbn: string, title: string) => {
    if (!window.confirm(`Delete ALL copies of "${title}" (${isbn})?\n\nThis cannot be undone.`)) return;
    logger.warn(`[UI] Admin delete book isbn='${isbn}'`);
    const res = await apiFetch(`/books/by-isbn/${encodeURIComponent(isbn)}`, { method: "DELETE" });
    if (res.ok || res.status === 204) {
      logger.warn(`[UI] Book deleted — isbn='${isbn}'`);
      showMsg(`All copies of "${title}" removed from catalog.`, "success");
      fetchData();
    } else {
      const err = await res.json().catch(() => ({}));
      logger.error(`[UI] Book delete FAILED — isbn='${isbn}' detail='${err.detail || "unknown"}'`);
      showMsg(err.detail || "Failed to delete book.", "error");
    }
  };

  const handleDeleteMember = async (member: any) => {
    if (!window.confirm(
      `Permanently delete member "${member.name}" (ID: ${member.member_code})?\n\n` +
      `All loan history will be erased. This cannot be undone.`
    )) return;
    logger.warn(`[UI] Admin delete member id=${member.id} '${member.name}'`);
    const res = await apiFetch(`/members/${member.id}`, { method: "DELETE" });
    if (res.ok) {
      logger.warn(`[UI] Member deleted — id=${member.id}`);
      showMsg(`Member "${member.name}" deleted.`, "success");
      setSelectedMemberForReturn(null);
      setMemberLoans([]);
      fetchData();
    } else {
      const err = await res.json().catch(() => ({}));
      logger.error(`[UI] Member delete BLOCKED — id=${member.id} detail='${err.detail || "unknown"}'`);
      showMsg(err.detail || "Failed to delete member.", "error");
    }
  };

  const handleDeleteMemberPane = async (member: any) => {
    if (!window.confirm(
      `Permanently delete member "${member.name}" (ID: ${member.member_code})?\n\n` +
      `All loan history will be erased. This cannot be undone.`
    )) return;
    logger.warn(`[UI] Admin delete member id=${member.id} '${member.name}'`);
    const res = await apiFetch(`/members/${member.id}`, { method: "DELETE" });
    if (res.ok) {
      logger.warn(`[UI] Member deleted — id=${member.id}`);
      showMsg(`Member "${member.name}" deleted.`, "success");
      setDeleteMemberTarget(null);
      setDeleteMemberSearch("");
      fetchData();
    } else {
      const err = await res.json().catch(() => ({}));
      logger.error(`[UI] Member delete BLOCKED — id=${member.id} detail='${err.detail || "unknown"}'`);
      showMsg(err.detail || "Failed to delete member.", "error");
    }
  };

  // Contact update handlers
  const filteredContactMembers = contactSearch.trim() === "" ? [] :
    members.filter((m: any) =>
      m.name.toLowerCase().includes(contactSearch.toLowerCase()) ||
      String(m.member_code).includes(contactSearch)
    );

  const handleSendContactOtp = async () => {
    if (!contactMember) return;
    logger.info(`[UI] Send contact-update OTP — member_id=${contactMember.id} '${contactMember.name}'`);
    setContactOtpLoading(true);
    const res = await apiFetch(`/members/${contactMember.id}/request-contact-otp`, {
      method: "POST",
      body: JSON.stringify({ member_id: contactMember.id, purpose: "update_contact" }),
    });
    setContactOtpLoading(false);
    if (res.ok) {
      const data = await res.json();
      if (data.delivered) {
        logger.info(`[UI] Contact OTP delivered — member_id=${contactMember.id}`);
      } else {
        logger.warn(`[UI] Contact OTP dev-mode — no delivery configured for member_id=${contactMember.id}`);
      }
      setContactOtpSent(true);
      setContactDevOtp(data.dev_otp || "");
    } else {
      logger.error(`[UI] Send contact OTP FAILED — member_id=${contactMember.id}`);
      showMsg("Failed to send OTP.", "error");
    }
  };

  const handleUpdateContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!contactMember) return;
    const fullNewPhone = contactForm.new_phone ? contactPhoneCode + contactForm.new_phone : undefined;
    logger.info(
      `[UI] Update contact — member_id=${contactMember.id} '${contactMember.name}' ` +
      `new_email='${contactForm.new_email || "—"}' new_phone='${fullNewPhone || "—"}'`
    );
    const res = await apiFetch(`/members/${contactMember.id}/update-contact`, {
      method: "PUT",
      body: JSON.stringify({
        new_email: contactForm.new_email || undefined,
        new_phone: fullNewPhone,
        otp_code: contactForm.otp_code,
        purpose: "update_contact",
      }),
    });
    if (res.ok) {
      logger.info(`[UI] Contact updated — member_id=${contactMember.id} '${contactMember.name}'`);
      showMsg("Member contact details updated successfully.", "success");
      setContactMember(null);
      setContactSearch("");
      setContactForm({ new_email: "", new_phone: "", otp_code: "" });
      setContactOtpSent(false);
      setContactVerified(false); setContactDevOtp("");
      fetchData();
    } else {
      const err = await res.json();
      logger.warn(`[UI] Contact update FAILED — member_id=${contactMember.id} reason='${err.detail || "unknown"}'`);
      showMsg(err.detail || "Failed to update contact.", "error");
    }
  };

  // ── Derived / filtered ────────────────────────────────────────────────────
  const filteredActiveLoans = activeLoans.filter(loan => {
    const matchesSearch =
      loan.member.name.toLowerCase().includes(loanSearch.toLowerCase()) ||
      loan.book.title.toLowerCase().includes(loanSearch.toLowerCase());
    if (!matchesSearch) return false;
    const remDays = calculateRemainingDays(loan.due_at);
    const daysOverdue = remDays < 0 ? Math.abs(remDays) : 0;
    if (loanTimeFilter === "OVERDUE_ALL") return daysOverdue > 0;
    if (loanTimeFilter === "OVERDUE_2") return daysOverdue > 2;
    if (loanTimeFilter === "OVERDUE_5") return daysOverdue > 5;
    if (loanTimeFilter === "OVERDUE_10") return daysOverdue > 10;
    if (loanTimeFilter === "OVERDUE_15") return daysOverdue > 15;
    if (loanTimeFilter === "OVERDUE_30") return daysOverdue > 30;
    return true;
  });

  const filteredReturnMembers = returnSearchQuery.trim() === "" ? [] :
    members.filter(m =>
      m.name.toLowerCase().includes(returnSearchQuery.toLowerCase()) ||
      String(m.member_code).includes(returnSearchQuery)
    );

  const filteredDeleteMembers = deleteMemberSearch.trim() === "" ? [] :
    members.filter((m: any) =>
      m.name.toLowerCase().includes(deleteMemberSearch.toLowerCase()) ||
      String(m.member_code).includes(deleteMemberSearch)
    );

  // Always use fresh member data from the members list for the delete pane
  const currentDeleteMember = deleteMemberTarget
    ? members.find(m => m.id === deleteMemberTarget.id) || deleteMemberTarget
    : null;

  // Real-time duplicate checks for registration form
  const emailAlreadyInUse = isValidEmail(memberForm.email) &&
    members.some((m: any) => m.email.toLowerCase() === memberForm.email.toLowerCase().trim());
  const fullRegPhone = memberForm.phone ? regPhoneCode + memberForm.phone : "";
  const phoneAlreadyInUse = isValidLocalPhone(memberForm.phone) &&
    members.some((m: any) => m.phone === fullRegPhone);

  // OTP settings from policy settings
  const otpEmailEnabled = policySettings.find(s => s.setting_key === "otp_new_member_email")?.setting_value === 1;
  const otpSmsEnabled = policySettings.find(s => s.setting_key === "otp_new_member_sms")?.setting_value === 1;

  // ── Render ────────────────────────────────────────────────────────────────
  return (
    <div className="min-h-screen bg-gray-50 py-8 px-4 sm:px-6 lg:px-8 font-sans">
      <div className="max-w-7xl mx-auto">

        {/* Header */}
        <div className="bg-gradient-to-r from-blue-700 to-indigo-600 rounded-3xl p-6 mb-8 shadow-lg text-white flex justify-between items-center">
          <div className="flex items-center gap-3">
            <div className="bg-white rounded-2xl p-1 shadow-md flex-shrink-0">
              <Image
                src="/logo.png"
                alt="Neighbourhood Library"
                width={56}
                height={56}
                priority
                className="rounded-xl"
              />
            </div>
            <div>
              <h1 className="text-2xl font-extrabold leading-tight">Neighbourhood Library</h1>
              <p className="text-blue-200 text-xs font-medium tracking-wide">Books. Community. Connection.</p>
            </div>
          </div>
          <div className="flex items-center gap-4">
            <div className="text-right hidden sm:block">
              <div className="text-sm font-bold">{user.username}</div>
              <div className={`text-xs px-2 py-0.5 rounded-full font-semibold inline-block mt-0.5 ${isAdmin ? "bg-yellow-400 text-yellow-900" : "bg-blue-300 text-blue-900"}`}>
                {user.role.toUpperCase()}
              </div>
            </div>
            <button onClick={logout} className="flex items-center gap-1.5 bg-white/20 hover:bg-white/30 text-white px-3 py-2 rounded-xl text-sm font-semibold transition-all">
              <LogOut className="w-4 h-4" /> Sign Out
            </button>
          </div>
        </div>

        {/* Toast */}
        {message.text && (
          <div className={`flex items-center gap-3 px-6 py-4 rounded-xl mb-8 shadow-sm text-white font-semibold transition-all ${message.type === "success" ? "bg-emerald-500" : "bg-red-500"}`}>
            {message.type === "success" ? <CheckCircle className="w-5 h-5" /> : <PlusCircle className="w-5 h-5 rotate-45" />}
            <span>{message.text}</span>
          </div>
        )}

        {/* Tabs */}
        <div className="bg-gray-200/60 p-1.5 rounded-2xl mb-8 shadow-inner overflow-x-auto flex whitespace-nowrap gap-2">
          {[
            { id: "OVERVIEW", label: "Overview", icon: <LayoutDashboard className="w-4 h-4" />, color: "amber" },
            { id: "MEMBERS", label: "Members & Returns", icon: <Users className="w-4 h-4" />, color: "blue" },
            { id: "STOCKS", label: "Inventory & History", icon: <FileText className="w-4 h-4" />, color: "slate" },
            { id: "BORROW", label: "Borrow Desk", icon: <BookOpen className="w-4 h-4" />, color: "green" },
            { id: "ADD_BOOK", label: "Add Book", icon: <PlusCircle className="w-4 h-4" />, color: "indigo" },
            ...(isAdmin ? [
              { id: "ADMIN", label: "Admin Policies", icon: <ShieldAlert className="w-4 h-4" />, color: "red" },
              { id: "STAFF_MGMT", label: "Staff Management", icon: <ShieldCheck className="w-4 h-4" />, color: "violet" },
            ] : []),
          ].map(tab => {
            const colorMap: Record<string, string> = {
              amber: "bg-amber-500", blue: "bg-blue-600", slate: "bg-slate-600", green: "bg-green-600",
              indigo: "bg-indigo-600", red: "bg-red-600", violet: "bg-violet-600",
            };
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as TabType)}
                className={`flex-1 flex items-center justify-center gap-2.5 px-5 py-3.5 rounded-xl font-bold text-sm transition-all duration-200 ${activeTab === tab.id ? `${colorMap[tab.color]} text-white shadow-md` : "text-gray-600 hover:bg-gray-200/50"}`}
              >
                {tab.icon} {tab.label}
              </button>
            );
          })}
        </div>

        {/* Tab content */}
        <div>

          {/* OVERVIEW */}
          {activeTab === "OVERVIEW" && (
            <div className="space-y-6">
              {/* Stat cards */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-5">
                {/* Books */}
                <button
                  onClick={() => setActiveTab("STOCKS")}
                  className="bg-white rounded-2xl p-6 shadow-sm border border-gray-200 hover:shadow-md hover:border-amber-300 transition-all text-left group"
                >
                  <div className="flex items-center gap-3 mb-4">
                    <div className="bg-amber-100 rounded-xl p-2.5 group-hover:bg-amber-200 transition-colors">
                      <BookOpen className="w-6 h-6 text-amber-600" />
                    </div>
                  </div>
                  <div className="text-4xl font-extrabold text-gray-900 mb-1">{groupedInventory.length}</div>
                  <div className="text-sm font-bold text-gray-700">Books in catalogue</div>
                  <div className="text-xs text-gray-500 mt-0.5">
                    {groupedInventory.reduce((s: number, b: any) => s + (b.available_copies || 0), 0)} copies available
                  </div>
                </button>

                {/* Members */}
                <button
                  onClick={() => setActiveTab("MEMBERS")}
                  className="bg-white rounded-2xl p-6 shadow-sm border border-gray-200 hover:shadow-md hover:border-blue-300 transition-all text-left group"
                >
                  <div className="flex items-center gap-3 mb-4">
                    <div className="bg-blue-100 rounded-xl p-2.5 group-hover:bg-blue-200 transition-colors">
                      <Users className="w-6 h-6 text-blue-600" />
                    </div>
                  </div>
                  <div className="text-4xl font-extrabold text-gray-900 mb-1">{members.length}</div>
                  <div className="text-sm font-bold text-gray-700">Registered members</div>
                  <div className="text-xs text-gray-500 mt-0.5">across the neighbourhood</div>
                </button>

                {/* Active Loans */}
                <button
                  onClick={() => setActiveTab("STOCKS")}
                  className="bg-white rounded-2xl p-6 shadow-sm border border-gray-200 hover:shadow-md hover:border-green-300 transition-all text-left group"
                >
                  <div className="flex items-center gap-3 mb-4">
                    <div className="bg-green-100 rounded-xl p-2.5 group-hover:bg-green-200 transition-colors">
                      <RefreshCcw className="w-6 h-6 text-green-600" />
                    </div>
                  </div>
                  <div className="text-4xl font-extrabold text-gray-900 mb-1">{activeLoans.length}</div>
                  <div className="text-sm font-bold text-gray-700">Active loans</div>
                  <div className="text-xs text-gray-500 mt-0.5">{activeLoans.length} total recorded</div>
                </button>

                {/* Overdue */}
                {(() => {
                  const overdueCount = activeLoans.filter((l: any) => calculateRemainingDays(l.due_at) < 0).length;
                  return (
                    <button
                      onClick={() => { setActiveTab("STOCKS"); setLoanTimeFilter("OVERDUE_ALL"); }}
                      className={`bg-white rounded-2xl p-6 shadow-sm border transition-all text-left group ${overdueCount > 0 ? "border-red-200 hover:shadow-md hover:border-red-400" : "border-gray-200 hover:shadow-md hover:border-gray-300"}`}
                    >
                      <div className="flex items-center gap-3 mb-4">
                        <div className={`rounded-xl p-2.5 transition-colors ${overdueCount > 0 ? "bg-red-100 group-hover:bg-red-200" : "bg-gray-100 group-hover:bg-gray-200"}`}>
                          <AlertTriangle className={`w-6 h-6 ${overdueCount > 0 ? "text-red-600" : "text-gray-400"}`} />
                        </div>
                      </div>
                      <div className={`text-4xl font-extrabold mb-1 ${overdueCount > 0 ? "text-red-600" : "text-gray-900"}`}>{overdueCount}</div>
                      <div className="text-sm font-bold text-gray-700">Overdue</div>
                      <div className={`text-xs mt-0.5 ${overdueCount > 0 ? "text-red-500 font-semibold" : "text-gray-500"}`}>
                        {overdueCount > 0 ? "needs follow-up" : "nothing overdue"}
                      </div>
                    </button>
                  );
                })()}
              </div>

              {/* Bottom panels */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Recently borrowed */}
                <div className="bg-white rounded-2xl p-6 shadow-sm border border-gray-200">
                  <h3 className="text-base font-bold text-gray-800 mb-4 flex items-center gap-2">
                    <Clock className="w-5 h-5 text-blue-500" /> Recently borrowed
                  </h3>
                  {activeLoans.length === 0 ? (
                    <p className="text-sm text-gray-500">
                      No loans yet.{" "}
                      <button onClick={() => setActiveTab("BORROW")} className="text-blue-600 font-semibold hover:underline">Record one →</button>
                    </p>
                  ) : (
                    <div className="space-y-2">
                      {(() => {
                        // Group by (isbn + borrowed_date + member_id) — same ISBN, same day, same member = one row
                        const seen = new Set<string>();
                        const groups: Array<{key: string; rep: any; count: number}> = [];
                        [...activeLoans]
                          .sort((a: any, b: any) => new Date(b.borrowed_at).getTime() - new Date(a.borrowed_at).getTime())
                          .forEach((loan: any) => {
                            const dateKey = new Date(loan.borrowed_at).toDateString();
                            const key = `${loan.book.isbn.trim().toUpperCase()}|${dateKey}|${loan.member_id}`;
                            if (!seen.has(key)) {
                              seen.add(key);
                              groups.push({
                                key,
                                rep: loan,
                                count: activeLoans.filter((l: any) =>
                                  l.book.isbn.trim().toUpperCase() === loan.book.isbn.trim().toUpperCase() &&
                                  new Date(l.borrowed_at).toDateString() === dateKey &&
                                  l.member_id === loan.member_id
                                ).length,
                              });
                            }
                          });
                        return groups.slice(0, 5).map(({ key, rep, count }) => {
                          const rem = calculateRemainingDays(rep.due_at);
                          return (
                            <div key={key} className="flex items-center gap-3 p-3 rounded-xl bg-gray-50 border border-gray-100">
                              <div className="bg-blue-100 rounded-lg p-2 flex-shrink-0"><BookOpen className="w-4 h-4 text-blue-600" /></div>
                              <div className="flex-1 min-w-0">
                                <div className="font-semibold text-sm text-gray-800 truncate flex items-center gap-1.5">
                                  {rep.book.title}
                                  {count > 1 && <span className="bg-blue-100 text-blue-700 text-xs font-bold px-1.5 py-0.5 rounded-full">{count}×</span>}
                                </div>
                                <div className="text-xs text-gray-500 truncate">{rep.member.name} · {new Date(rep.borrowed_at).toLocaleDateString()}</div>
                              </div>
                              <div className={`text-xs font-bold px-2 py-1 rounded-full flex-shrink-0 ${rem < 0 ? "bg-red-100 text-red-700" : rem <= 3 ? "bg-amber-100 text-amber-700" : "bg-green-100 text-green-700"}`}>
                                {rem < 0 ? `${Math.abs(rem)}d overdue` : `${rem}d left`}
                              </div>
                            </div>
                          );
                        });
                      })()}
                      {activeLoans.length > 5 && (
                        <button onClick={() => setActiveTab("STOCKS")} className="text-sm text-blue-600 font-semibold hover:underline w-full text-center pt-1">
                          View all {activeLoans.length} active loans →
                        </button>
                      )}
                    </div>
                  )}
                </div>

                {/* Overdue & fines */}
                {(() => {
                  const overdueLoans = [...activeLoans]
                    .filter((l: any) => calculateRemainingDays(l.due_at) < 0)
                    .sort((a: any, b: any) => calculateRemainingDays(a.due_at) - calculateRemainingDays(b.due_at));
                  const totalEstFine = overdueLoans.reduce((sum: number, l: any) => {
                    const d = Math.abs(calculateRemainingDays(l.due_at));
                    return sum + calculateFine(d);
                  }, 0);
                  return (
                    <div className="bg-white rounded-2xl p-6 shadow-sm border border-gray-200">
                      <div className="flex items-center justify-between mb-4">
                        <h3 className="text-base font-bold text-gray-800 flex items-center gap-2">
                          <AlertTriangle className="w-5 h-5 text-amber-500" /> Overdue &amp; fines
                        </h3>
                        {overdueLoans.length > 0 && totalEstFine > 0 && (
                          <span className="text-xs font-bold text-red-700 bg-red-100 px-2.5 py-1 rounded-full">
                            Est. ₹{totalEstFine.toFixed(2)} total
                          </span>
                        )}
                      </div>
                      {overdueLoans.length === 0 ? (
                        <p className="text-sm text-gray-500">Nothing overdue. Good work.</p>
                      ) : (
                        <div className="space-y-2">
                          {overdueLoans.slice(0, 5).map((loan: any) => {
                            const rem = calculateRemainingDays(loan.due_at);
                            const daysOverdue = Math.abs(rem);
                            const fine = calculateFine(daysOverdue);
                            return (
                              <div key={loan.id} className="flex items-center gap-3 p-3 rounded-xl bg-red-50 border border-red-100">
                                <div className="bg-red-100 rounded-lg p-2 flex-shrink-0"><AlertTriangle className="w-4 h-4 text-red-600" /></div>
                                <div className="flex-1 min-w-0">
                                  <div className="font-semibold text-sm text-gray-800 truncate">{loan.book.title}</div>
                                  <div className="text-xs text-gray-500 truncate">{loan.member.name}</div>
                                </div>
                                <div className="flex flex-col items-end gap-0.5 flex-shrink-0">
                                  <div className="text-xs font-bold text-red-700 px-2 py-0.5 rounded-full bg-red-100">
                                    {daysOverdue}d overdue
                                  </div>
                                  {fine > 0 ? (
                                    <div className="text-xs font-semibold text-red-600">₹{fine.toFixed(2)} est.</div>
                                  ) : (
                                    <div className="text-xs text-gray-400">no fine tier</div>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                          {overdueLoans.length > 5 && (
                            <button
                              onClick={() => { setActiveTab("STOCKS"); setLoanTimeFilter("OVERDUE_ALL"); }}
                              className="text-sm text-red-600 font-semibold hover:underline w-full text-center pt-1"
                            >
                              View all {overdueLoans.length} overdue →
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })()}
              </div>
            </div>
          )}

          {/* MEMBERS */}
          {activeTab === "MEMBERS" && (
            <div className="space-y-8">
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
                {/* Register */}
                <div className="lg:col-span-4 bg-white p-6 rounded-2xl shadow-sm border border-gray-200 h-fit">
                  <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center"><User className="mr-2 text-blue-600" /> Register Member</h2>
                  <form onSubmit={handleCreateMember} className="space-y-3">
                    <input className="w-full p-3 border rounded-xl bg-gray-50 text-sm" placeholder="Full Name" required value={memberForm.name} onChange={e => setMemberForm({ ...memberForm, name: e.target.value })} />
                    {/* Email with inline OTP */}
                    <div className="space-y-1.5">
                      <div className="flex gap-2">
                        <input
                          className="flex-1 p-3 border rounded-xl bg-gray-50 text-sm min-w-0"
                          placeholder="Email"
                          type="email"
                          required
                          value={memberForm.email}
                          onChange={e => {
                            setMemberForm({ ...memberForm, email: e.target.value, email_otp: "" });
                            setEmailOtpSent(false); setEmailDevOtp(""); setEmailVerified(false);
                          }}
                        />
                        {otpEmailEnabled && (
                          <button
                            type="button"
                            onClick={() => handleSendPreVerify("verify_email")}
                            disabled={emailOtpLoading || !isValidEmail(memberForm.email) || emailVerified || emailAlreadyInUse}
                            className={`flex items-center gap-1 px-3 py-2 rounded-xl text-xs font-bold whitespace-nowrap transition-all flex-shrink-0 ${
                              emailVerified
                                ? "bg-green-500 text-white cursor-default"
                                : emailOtpSent
                                ? "bg-amber-500 hover:bg-amber-600 text-white disabled:opacity-50"
                                : "bg-blue-500 hover:bg-blue-600 text-white disabled:opacity-50"
                            }`}
                          >
                            {emailVerified
                              ? <><CheckCircle className="w-3.5 h-3.5" />&nbsp;Verified</>
                              : emailOtpLoading ? "Sending…"
                              : emailOtpSent ? <><RefreshCcw className="w-3 h-3" />&nbsp;Resend</>
                              : <><Send className="w-3.5 h-3.5" />&nbsp;Send OTP</>}
                          </button>
                        )}
                      </div>
                      {!isValidEmail(memberForm.email) && memberForm.email && (
                        <p className="text-xs text-red-500">Enter a valid email address.</p>
                      )}
                      {emailAlreadyInUse && (
                        <p className="text-xs text-red-600 font-semibold">Email ID is already linked to another member.</p>
                      )}
                      {emailDevOtp && emailOtpSent && !emailVerified && (
                        <div className="bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 text-xs">
                          <p className="text-amber-800 font-bold">Dev mode OTP: <strong className="font-mono text-sm tracking-widest">{emailDevOtp}</strong></p>
                          <p className="text-amber-600">Set SMTP_* in .env for real email delivery</p>
                        </div>
                      )}
                      {otpEmailEnabled && emailOtpSent && !emailVerified && (
                        <div className="flex gap-2">
                          <input
                            className="w-28 p-2.5 border rounded-xl bg-amber-50 text-sm font-mono text-center tracking-widest flex-shrink-0"
                            placeholder="000000"
                            maxLength={6}
                            value={memberForm.email_otp}
                            onChange={e => setMemberForm({ ...memberForm, email_otp: e.target.value.replace(/\D/g, "").slice(0, 6) })}
                          />
                          <button
                            type="button"
                            disabled={memberForm.email_otp.length !== 6 || emailVerifyLoading}
                            onClick={handleVerifyEmailOtp}
                            className="flex-1 py-2.5 rounded-xl text-sm font-bold bg-blue-600 hover:bg-blue-700 disabled:bg-gray-200 disabled:text-gray-400 text-white transition-all"
                          >
                            {emailVerifyLoading ? "Checking…" : "Verify"}
                          </button>
                        </div>
                      )}
                    </div>
                    {/* Phone with inline OTP */}
                    <div className="space-y-1.5">
                      <div className="flex gap-2">
                        <select
                          className="border rounded-xl bg-gray-50 text-sm p-3 w-28 flex-shrink-0"
                          value={regPhoneCode}
                          onChange={e => { setRegPhoneCode(e.target.value); setSmsOtpSent(false); setSmsDevOtp(""); setPhoneVerified(false); }}
                        >
                          {COUNTRY_CODES.map(c => (
                            <option key={c.code} value={c.code}>{c.flag} {c.code}</option>
                          ))}
                        </select>
                        <input
                          className="flex-1 p-3 border rounded-xl bg-gray-50 text-sm min-w-0"
                          placeholder="Phone (optional)"
                          value={memberForm.phone}
                          onChange={e => {
                            setMemberForm({ ...memberForm, phone: e.target.value, phone_otp: "" });
                            setSmsOtpSent(false); setSmsDevOtp(""); setPhoneVerified(false);
                          }}
                        />
                        {otpSmsEnabled && memberForm.phone && (
                          <button
                            type="button"
                            onClick={() => handleSendPreVerify("verify_phone")}
                            disabled={smsOtpLoading || !isValidLocalPhone(memberForm.phone) || phoneVerified || phoneAlreadyInUse}
                            className={`flex items-center gap-1 px-3 py-2 rounded-xl text-xs font-bold whitespace-nowrap transition-all flex-shrink-0 ${
                              phoneVerified
                                ? "bg-green-500 text-white cursor-default"
                                : smsOtpSent
                                ? "bg-amber-500 hover:bg-amber-600 text-white disabled:opacity-50"
                                : "bg-blue-500 hover:bg-blue-600 text-white disabled:opacity-50"
                            }`}
                          >
                            {phoneVerified
                              ? <><CheckCircle className="w-3.5 h-3.5" />&nbsp;Verified</>
                              : smsOtpLoading ? "Sending…"
                              : smsOtpSent ? <><RefreshCcw className="w-3 h-3" />&nbsp;Resend</>
                              : <><Send className="w-3.5 h-3.5" />&nbsp;Send OTP</>}
                          </button>
                        )}
                      </div>
                      {!isValidLocalPhone(memberForm.phone) && memberForm.phone && (
                        <p className="text-xs text-red-500">Enter 7–12 digit local number (no country code).</p>
                      )}
                      {phoneAlreadyInUse && (
                        <p className="text-xs text-red-600 font-semibold">Phone number is already linked to another member.</p>
                      )}
                      {smsDevOtp && smsOtpSent && !phoneVerified && (
                        <div className="bg-amber-50 border border-amber-200 rounded-lg px-3 py-2 text-xs">
                          <p className="text-amber-800 font-bold">Dev mode OTP: <strong className="font-mono text-sm tracking-widest">{smsDevOtp}</strong></p>
                          <p className="text-amber-600">Set SMS provider in .env for real delivery</p>
                        </div>
                      )}
                      {otpSmsEnabled && smsOtpSent && !phoneVerified && memberForm.phone && (
                        <div className="flex gap-2">
                          <input
                            className="w-28 p-2.5 border rounded-xl bg-amber-50 text-sm font-mono text-center tracking-widest flex-shrink-0"
                            placeholder="000000"
                            maxLength={6}
                            value={memberForm.phone_otp}
                            onChange={e => setMemberForm({ ...memberForm, phone_otp: e.target.value.replace(/\D/g, "").slice(0, 6) })}
                          />
                          <button
                            type="button"
                            disabled={memberForm.phone_otp.length !== 6 || smsVerifyLoading}
                            onClick={handleVerifySmsOtp}
                            className="flex-1 py-2.5 rounded-xl text-sm font-bold bg-blue-600 hover:bg-blue-700 disabled:bg-gray-200 disabled:text-gray-400 text-white transition-all"
                          >
                            {smsVerifyLoading ? "Checking…" : "Verify"}
                          </button>
                        </div>
                      )}
                    </div>
                    <button type="submit" disabled={emailAlreadyInUse || phoneAlreadyInUse}
                      className={`w-full py-3 rounded-xl font-bold transition-all ${(emailAlreadyInUse || phoneAlreadyInUse) ? 'bg-gray-300 text-gray-500 cursor-not-allowed' : 'bg-blue-600 hover:bg-blue-700 text-white'}`}>
                      Register
                    </button>
                  </form>
                </div>

                {/* Lookup & Returns */}
                <div className="lg:col-span-8 bg-white p-6 rounded-2xl shadow-sm border border-gray-200">
                  <h2 className="text-xl font-bold text-gray-800 mb-4">Member Lookup & Returns</h2>
                  <div className="relative">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4" />
                    <input className="w-full pl-9 p-3 border rounded-xl mb-4 bg-gray-50 focus:bg-white focus:ring-2 focus:ring-blue-500 outline-none transition-all" placeholder="Search by name or ID…" value={returnSearchQuery} onChange={e => { setReturnSearchQuery(e.target.value); setSelectedMemberForReturn(null); }} />
                  </div>

                  {returnSearchQuery && filteredReturnMembers.length > 0 && !selectedReturnMember && (
                    <div className="absolute z-20 w-full max-w-lg bg-white border rounded-xl shadow-lg max-h-48 overflow-y-auto">
                      {filteredReturnMembers.map(m => (
                        <div key={m.id} className="p-3 border-b cursor-pointer hover:bg-gray-50 flex justify-between" onClick={() => { setSelectedMemberForReturn(m); fetchMemberHistory(m.id); setReturnSearchQuery(""); }}>
                          <span className="font-bold">{m.name} {m.is_blacklisted && <span className="text-red-600 text-xs ml-2">(BLACKLISTED)</span>}</span>
                          <span className="bg-blue-100 text-blue-800 px-2 rounded">{m.member_code}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {selectedReturnMember && (
                    <div className="mt-2 border p-4 rounded-xl bg-gray-50">
                      <div className="flex justify-between items-center mb-4">
                        <h3 className="font-bold text-lg">{selectedReturnMember.name}'s Active Loans ({memberLoans.length})</h3>
                        <button onClick={() => { setSelectedMemberForReturn(null); setMemberLoans([]); }} className="bg-white border px-3 py-1 rounded text-sm font-bold shadow-sm hover:bg-gray-100">Clear</button>
                      </div>
                      {memberLoans.length === 0 ? <p className="text-gray-500 text-sm">No active loans.</p> : (() => {
                        // Group by (isbn + due_date) — same ISBN + same due date = borrowed together
                        const seen = new Set<string>();
                        const loanGroups: Array<{key: string; loans: any[]}> = [];
                        memberLoans.forEach(loan => {
                          const dueDateKey = new Date(loan.due_at).toDateString();
                          const key = `${loan.book.isbn.trim().toUpperCase()}|${dueDateKey}`;
                          if (!seen.has(key)) {
                            seen.add(key);
                            loanGroups.push({
                              key,
                              loans: memberLoans.filter(l =>
                                l.book.isbn.trim().toUpperCase() === loan.book.isbn.trim().toUpperCase() &&
                                new Date(l.due_at).toDateString() === dueDateKey
                              ),
                            });
                          }
                        });
                        return loanGroups.map(({ key, loans }) => {
                          const first = loans[0];
                          const remDays = calculateRemainingDays(first.due_at);
                          const isOverdue = remDays < 0;
                          const qty = returnQty[key] ?? loans.length;
                          return (
                            <div key={key} className="bg-white p-3 border rounded-lg mb-2">
                              <div className="flex justify-between items-start gap-3">
                                <div className="min-w-0 flex-1">
                                  <div className="font-bold flex items-center gap-2">
                                    {first.book.title}
                                    {loans.length > 1 && (
                                      <span className="bg-blue-100 text-blue-700 text-xs font-bold px-2 py-0.5 rounded-full">{loans.length} copies</span>
                                    )}
                                  </div>
                                  <div className="text-xs text-gray-500 mt-0.5">
                                    Due: {new Date(first.due_at).toLocaleDateString()} |{" "}
                                    <span className={isOverdue ? "text-red-500 font-bold" : "text-green-600"}>
                                      {isOverdue ? `Overdue by ${Math.abs(remDays)} days` : `${remDays} days left`}
                                    </span>
                                  </div>
                                </div>
                                <div className="flex items-center gap-2 flex-shrink-0">
                                  {loans.length > 1 && (
                                    <div className="flex items-center gap-1 bg-gray-50 border rounded-lg px-2 py-1.5">
                                      <button
                                        onClick={() => setReturnQty(prev => ({ ...prev, [key]: Math.max(1, (prev[key] ?? loans.length) - 1) }))}
                                        disabled={qty <= 1}
                                        className="text-gray-400 hover:text-red-600 disabled:opacity-30 transition-colors">
                                        <MinusCircle className="w-4 h-4" />
                                      </button>
                                      <span className="w-5 text-center text-sm font-bold text-gray-800">{qty}</span>
                                      <button
                                        onClick={() => setReturnQty(prev => ({ ...prev, [key]: Math.min(loans.length, (prev[key] ?? loans.length) + 1) }))}
                                        disabled={qty >= loans.length}
                                        className="text-gray-400 hover:text-green-600 disabled:opacity-30 transition-colors">
                                        <PlusCircle className="w-4 h-4" />
                                      </button>
                                    </div>
                                  )}
                                  <button
                                    onClick={() => handleReturnGroup(key, loans, qty)}
                                    className="bg-red-100 text-red-700 px-3 py-2 rounded-lg font-bold text-sm hover:bg-red-200 whitespace-nowrap">
                                    Check In{loans.length > 1 ? ` (${qty})` : ""}
                                  </button>
                                </div>
                              </div>
                            </div>
                          );
                        });
                      })()}
                    </div>
                  )}
                </div>
              </div>

              {/* Update Member Contact + Delete Member (2-col when admin) */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
              <div className={`${isAdmin ? "lg:col-span-7" : "lg:col-span-12"} bg-white p-6 rounded-2xl shadow-sm border border-gray-200`}>
                <h2 className="text-xl font-bold text-gray-800 mb-4 flex items-center gap-2">
                  <RefreshCcw className="w-5 h-5 text-orange-500" /> Update Member Contact Details
                </h2>
                <p className="text-sm text-gray-500 mb-4">An OTP will be sent to the member's current email and phone to authorise the change.</p>

                {/* Member search */}
                {!contactMember && (
                  <div className="relative max-w-md">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4" />
                    <input
                      className="w-full pl-9 p-3 border rounded-xl bg-gray-50 focus:bg-white focus:ring-2 focus:ring-orange-400 outline-none text-sm"
                      placeholder="Search member by name or ID…"
                      value={contactSearch}
                      onChange={e => setContactSearch(e.target.value)}
                    />
                    {filteredContactMembers.length > 0 && (
                      <div className="absolute z-20 left-0 right-0 mt-1 bg-white border rounded-xl shadow-lg max-h-48 overflow-y-auto">
                        {filteredContactMembers.map((m: any) => (
                          <div key={m.id} className="p-3 border-b cursor-pointer hover:bg-gray-50 flex justify-between text-sm"
                            onClick={() => { setContactMember(m); setContactSearch(""); setContactOtpSent(false); setContactDevOtp(""); setContactForm({ new_email: "", new_phone: "", otp_code: "" }); }}>
                            <span className="font-semibold">{m.name}</span>
                            <span className="text-gray-500">{m.email} · {m.phone || "no phone"} · #{m.member_code}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {contactMember && (
                  <div className="border rounded-xl p-5 bg-gray-50 max-w-lg space-y-4">
                    <div className="flex justify-between items-start">
                      <div>
                        <p className="font-bold text-gray-800">{contactMember.name} <span className="text-xs text-blue-600 ml-1">#{contactMember.member_code}</span></p>
                        <p className="text-sm text-gray-500 mt-0.5">Current email: <strong>{contactMember.email}</strong></p>
                        <p className="text-sm text-gray-500">Current phone: <strong>{contactMember.phone || "—"}</strong></p>
                      </div>
                      <button onClick={() => { setContactMember(null); setContactOtpSent(false); setContactVerified(false); setContactForm({ new_email: "", new_phone: "", otp_code: "" }); setContactDevOtp(""); }} className="text-gray-400 hover:text-gray-600"><X className="w-4 h-4" /></button>
                    </div>

                    {/* Send OTP → Verify → Update form */}
                    <div className="space-y-2">
                      <div className="flex items-center gap-3">
                        <button
                          onClick={handleSendContactOtp}
                          disabled={contactOtpLoading || contactVerified}
                          className={`flex items-center gap-2 px-4 py-2 rounded-xl font-bold text-sm transition-all disabled:opacity-60 ${
                            contactVerified
                              ? "bg-green-500 text-white cursor-default"
                              : contactOtpSent
                              ? "bg-amber-500 hover:bg-amber-600 text-white"
                              : "bg-orange-500 hover:bg-orange-600 text-white"
                          }`}
                        >
                          {contactVerified
                            ? <><CheckCircle className="w-4 h-4" /> Verified</>
                            : contactOtpLoading ? "Sending…"
                            : contactOtpSent ? <><RefreshCcw className="w-4 h-4" /> Resend OTP</>
                            : <><Send className="w-4 h-4" /> Send OTP</>}
                        </button>
                        {!contactVerified && (
                          <p className="text-xs text-gray-500">Sends to current email{contactMember.phone ? " & phone" : ""}</p>
                        )}
                      </div>
                      {contactDevOtp && contactOtpSent && !contactVerified && (
                        <div className="bg-amber-50 border border-amber-200 rounded-lg px-3 py-2.5 text-xs">
                          <p className="text-amber-800 font-bold">Dev mode OTP: <strong className="font-mono text-base tracking-widest">{contactDevOtp}</strong></p>
                          <p className="text-amber-600">Set SMTP_* / SMS provider in .env for real delivery</p>
                        </div>
                      )}
                      {contactOtpSent && !contactVerified && !contactDevOtp && (
                        <p className="text-xs text-emerald-600 font-semibold flex items-center gap-1.5 bg-emerald-50 border border-emerald-200 rounded-lg px-3 py-2">
                          <CheckCircle className="w-4 h-4 flex-shrink-0" />
                          OTP sent to <strong>{contactMember.email}</strong>{contactMember.phone ? <> &amp; <strong>{contactMember.phone}</strong></> : null}
                        </p>
                      )}
                      {contactOtpSent && !contactVerified && (
                        <div className="flex gap-2">
                          <input
                            className="w-28 p-2.5 border rounded-xl bg-amber-50 text-sm font-mono text-center tracking-widest flex-shrink-0"
                            placeholder="000000"
                            maxLength={6}
                            value={contactForm.otp_code}
                            onChange={e => setContactForm({ ...contactForm, otp_code: e.target.value.replace(/\D/g, "").slice(0, 6) })}
                          />
                          <button
                            type="button"
                            disabled={contactForm.otp_code.length !== 6}
                            onClick={() => { if (contactForm.otp_code.length === 6) setContactVerified(true); }}
                            className="flex-1 py-2.5 rounded-xl text-sm font-bold bg-orange-500 hover:bg-orange-600 disabled:bg-gray-200 disabled:text-gray-400 text-white transition-all"
                          >
                            Verify OTP
                          </button>
                        </div>
                      )}
                    </div>

                    {contactVerified && (
                      <form onSubmit={handleUpdateContact} className="space-y-3 pt-1">
                        <input
                          className="w-full p-2.5 border rounded-xl bg-white text-sm"
                          type="email"
                          placeholder="New email (leave blank to keep current)"
                          value={contactForm.new_email}
                          onChange={e => setContactForm({ ...contactForm, new_email: e.target.value })}
                        />
                        <div className="flex gap-2">
                          <select
                            className="border rounded-xl bg-white text-sm p-2.5 w-28 flex-shrink-0"
                            value={contactPhoneCode}
                            onChange={e => setContactPhoneCode(e.target.value)}
                          >
                            {COUNTRY_CODES.map(c => (
                              <option key={c.code} value={c.code}>{c.flag} {c.code}</option>
                            ))}
                          </select>
                          <input
                            className="flex-1 p-2.5 border rounded-xl bg-white text-sm"
                            placeholder="New phone (leave blank to keep)"
                            value={contactForm.new_phone}
                            onChange={e => setContactForm({ ...contactForm, new_phone: e.target.value })}
                          />
                        </div>
                        <button type="submit" className="w-full bg-orange-500 hover:bg-orange-600 text-white py-2.5 rounded-xl font-bold text-sm transition-all">
                          Confirm Update
                        </button>
                      </form>
                    )}
                  </div>
                )}
              </div>

              {/* Delete Member — admin only */}
              {isAdmin && (
                <div className="lg:col-span-5 bg-white p-6 rounded-2xl shadow-sm border border-gray-200 h-fit">
                  <h2 className="text-xl font-bold text-gray-800 mb-1 flex items-center gap-2">
                    <UserX className="w-5 h-5 text-red-600" /> Delete Member
                    <span className="ml-1 bg-yellow-400 text-yellow-900 text-xs font-bold px-2 py-0.5 rounded-full">ADMIN</span>
                  </h2>
                  <p className="text-sm text-gray-500 mb-4">Permanently remove a member. All loans must be returned and fines cleared first.</p>

                  {!deleteMemberTarget && (
                    <div className="relative">
                      <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4" />
                      <input
                        className="w-full pl-9 p-3 border rounded-xl bg-gray-50 focus:bg-white focus:ring-2 focus:ring-red-400 outline-none text-sm"
                        placeholder="Search member by name or ID…"
                        value={deleteMemberSearch}
                        onChange={e => setDeleteMemberSearch(e.target.value)}
                      />
                      {filteredDeleteMembers.length > 0 && (
                        <div className="absolute z-20 left-0 right-0 mt-1 bg-white border rounded-xl shadow-lg max-h-48 overflow-y-auto">
                          {filteredDeleteMembers.map((m: any) => (
                            <div key={m.id} className="p-3 border-b cursor-pointer hover:bg-gray-50 flex justify-between text-sm"
                              onClick={() => { setDeleteMemberTarget(m); setDeleteMemberSearch(""); }}>
                              <span className="font-semibold">{m.name}</span>
                              <span className="text-gray-500 text-xs">#{m.member_code}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {currentDeleteMember && (() => {
                    const activeLoanCount = activeLoans.filter((l: any) => l.member_id === currentDeleteMember.id).length;
                    const unpaidFines = parseFloat(currentDeleteMember.total_unpaid_fines || 0);
                    const canDelete = activeLoanCount === 0 && unpaidFines === 0;
                    return (
                      <div className="border rounded-xl p-4 bg-gray-50 space-y-3">
                        <div className="flex justify-between items-start">
                          <div>
                            <p className="font-bold text-gray-800">{currentDeleteMember.name}</p>
                            <p className="text-sm text-gray-500">#{currentDeleteMember.member_code} · {currentDeleteMember.email}</p>
                          </div>
                          <button onClick={() => { setDeleteMemberTarget(null); setDeleteMemberSearch(""); }} className="text-gray-400 hover:text-gray-600 flex-shrink-0 ml-2"><X className="w-4 h-4" /></button>
                        </div>
                        <div className="space-y-2">
                          <div className={`flex items-center gap-2 text-sm font-semibold px-3 py-2 rounded-lg ${activeLoanCount === 0 ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}`}>
                            {activeLoanCount === 0 ? <CheckCircle className="w-4 h-4 flex-shrink-0" /> : <X className="w-4 h-4 flex-shrink-0" />}
                            {activeLoanCount === 0 ? "No active loans" : `${activeLoanCount} book${activeLoanCount > 1 ? "s" : ""} on loan — check in first`}
                          </div>
                          <div className={`flex items-center gap-2 text-sm font-semibold px-3 py-2 rounded-lg ${unpaidFines === 0 ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}`}>
                            {unpaidFines === 0 ? <CheckCircle className="w-4 h-4 flex-shrink-0" /> : <X className="w-4 h-4 flex-shrink-0" />}
                            {unpaidFines === 0 ? "No unpaid fines" : `₹${unpaidFines.toFixed(2)} unpaid — clear via Admin Policies`}
                          </div>
                        </div>
                        <button
                          disabled={!canDelete}
                          onClick={() => handleDeleteMemberPane(currentDeleteMember)}
                          className={`w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-bold text-sm transition-all ${canDelete ? "bg-red-600 hover:bg-red-700 text-white" : "bg-gray-200 text-gray-400 cursor-not-allowed"}`}
                        >
                          <UserX className="w-4 h-4" />
                          {canDelete ? "Delete Member Permanently" : "Resolve issues above first"}
                        </button>
                      </div>
                    );
                  })()}
                </div>
              )}

              </div>{/* end 2-col grid */}
            </div>
          )}

          {/* STOCKS */}
          {activeTab === "STOCKS" && (
            <div className="grid gap-8">
              <div className="bg-white p-6 rounded-2xl shadow-sm border">
                <div className="flex flex-col sm:flex-row justify-between sm:items-center gap-4 mb-6">
                  <h3 className="text-xl font-bold flex items-center gap-2"><BookOpen className="text-slate-600" /> All Active Loans</h3>
                  <div className="flex flex-wrap gap-4">
                    <input type="text" placeholder="Search Member/Book…" className="border p-2 rounded-lg text-sm bg-gray-50" value={loanSearch} onChange={e => setLoanSearch(e.target.value)} />
                    <select className="border p-2 rounded-lg text-sm font-semibold text-red-600 bg-gray-50" value={loanTimeFilter} onChange={e => setLoanTimeFilter(e.target.value)}>
                      <option value="ALL">All Active</option>
                      <option value="OVERDUE_ALL">All Overdue</option>
                      <option value="OVERDUE_2">Overdue &gt; 2 Days</option>
                      <option value="OVERDUE_5">Overdue &gt; 5 Days</option>
                      <option value="OVERDUE_10">Overdue &gt; 10 Days</option>
                      <option value="OVERDUE_15">Overdue &gt; 15 Days</option>
                      <option value="OVERDUE_30">Overdue &gt; 30 Days</option>
                    </select>
                  </div>
                </div>
                <div className="overflow-x-auto rounded-xl border border-gray-200">
                  <table className="min-w-full text-left text-sm border-collapse">
                    <thead className="bg-slate-50 border-b">
                      <tr><th className="p-3 font-bold text-gray-500">Book</th><th className="p-3 font-bold text-gray-500">Borrower</th><th className="p-3 font-bold text-gray-500">Timeline</th><th className="p-3 text-center font-bold text-gray-500">Overdue Fine</th><th className="p-3 text-right font-bold text-gray-500">Action</th></tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {filteredActiveLoans.map(loan => {
                        const remDays = calculateRemainingDays(loan.due_at);
                        const isOverdue = remDays < 0;
                        return (
                          <tr key={loan.id} className="hover:bg-gray-50">
                            <td className="p-3 font-bold">{loan.book.title}<br /><span className="font-mono text-xs text-gray-500 font-normal">{loan.book.isbn}</span></td>
                            <td className="p-3 font-semibold">{loan.member.name}<br /><span className="text-xs text-blue-600 font-bold">ID: {loan.member.member_code}</span></td>
                            <td className="p-3"><span className={`px-2 py-1 rounded text-xs font-bold ${isOverdue ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}`}>{isOverdue ? `Overdue by ${Math.abs(remDays)} days` : `${remDays} days left`}</span></td>
                            <td className="p-3 text-center">
                              {isOverdue ? (() => {
                                const fine = calculateFine(Math.abs(remDays));
                                return fine > 0
                                  ? <span className="px-2 py-1 rounded text-xs font-bold bg-red-100 text-red-700">₹{fine.toFixed(2)}</span>
                                  : <span className="text-xs text-gray-400">₹0 — no tier</span>;
                              })() : <span className="text-xs text-gray-400">—</span>}
                            </td>
                            <td className="p-3 text-right"><button onClick={() => handleReturn(loan.book.id)} className="bg-red-50 text-red-600 px-3 py-1.5 rounded font-bold text-xs hover:bg-red-100">Return</button></td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
              <div className="bg-white p-6 rounded-2xl shadow-sm border">
                <h3 className="text-xl font-bold flex items-center gap-2 mb-6"><Library className="text-emerald-500" /> Master Inventory Stock</h3>
                <div className="overflow-x-auto rounded-xl border border-gray-200">
                  <table className="min-w-full text-left text-sm border-collapse">
                    <thead className="bg-slate-50 border-b">
                      <tr>
                        <th className="p-3 font-bold text-gray-500">Book</th>
                        <th className="p-3 font-bold text-gray-500">ISBN</th>
                        <th className="p-3 text-center font-bold text-gray-500">Availability</th>
                        {isAdmin && <th className="p-3 text-center font-bold text-gray-500">Actions</th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {groupedInventory.map((item, i) => {
                        const loaned = item.total_copies - item.available_copies;
                        const isEditing = editingIsbn === item.isbn;
                        return (
                          <React.Fragment key={i}>
                            <tr className={`hover:bg-gray-50 ${isEditing ? "bg-indigo-50" : ""}`}>
                              <td className="p-3 font-bold">{item.title}<br /><span className="text-xs text-gray-500 font-normal">{item.author}</span></td>
                              <td className="p-3 font-mono text-xs">{item.isbn}</td>
                              <td className="p-3 text-center">
                                <span className={`px-3 py-1 rounded-lg font-bold text-xs ${item.available_copies > 0 ? "bg-emerald-50 text-emerald-700" : "bg-rose-50 text-rose-700"}`}>
                                  {item.available_copies} / {item.total_copies}
                                </span>
                                {loaned > 0 && <span className="block text-xs text-amber-600 font-semibold mt-1">{loaned} on loan</span>}
                              </td>
                              {isAdmin && (
                                <td className="p-3 text-center">
                                  <div className="flex items-center justify-center gap-2">
                                    <button
                                      onClick={() => isEditing ? setEditingIsbn(null) : handleEditBookOpen(item)}
                                      className={`p-1.5 rounded-lg transition-all ${isEditing ? "bg-gray-200 text-gray-600 hover:bg-gray-300" : "bg-indigo-50 text-indigo-600 hover:bg-indigo-100"}`}
                                      title={isEditing ? "Cancel edit" : "Edit book"}
                                    >
                                      {isEditing ? <X className="w-4 h-4" /> : <Pencil className="w-4 h-4" />}
                                    </button>
                                    <button
                                      onClick={() => handleDeleteBook(item.isbn, item.title)}
                                      disabled={loaned > 0}
                                      className="p-1.5 rounded-lg bg-red-50 text-red-500 hover:bg-red-100 transition-all disabled:opacity-30 disabled:cursor-not-allowed"
                                      title={loaned > 0 ? `Cannot delete — ${loaned} cop(ies) on loan` : "Delete all copies"}
                                    >
                                      <Trash2 className="w-4 h-4" />
                                    </button>
                                  </div>
                                </td>
                              )}
                            </tr>
                            {isAdmin && isEditing && (
                              <tr className="bg-indigo-50 border-b-2 border-indigo-200">
                                <td colSpan={4} className="p-4">
                                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                                    <div>
                                      <label className="block text-xs font-semibold text-gray-600 mb-1">Title</label>
                                      <input
                                        className="w-full p-2 border border-gray-200 rounded-lg text-sm bg-white focus:ring-2 focus:ring-indigo-400 outline-none"
                                        value={editBookForm.title}
                                        onChange={e => setEditBookForm({ ...editBookForm, title: e.target.value })}
                                      />
                                    </div>
                                    <div>
                                      <label className="block text-xs font-semibold text-gray-600 mb-1">Author</label>
                                      <input
                                        className="w-full p-2 border border-gray-200 rounded-lg text-sm bg-white focus:ring-2 focus:ring-indigo-400 outline-none"
                                        value={editBookForm.author}
                                        onChange={e => setEditBookForm({ ...editBookForm, author: e.target.value })}
                                      />
                                    </div>
                                    <div>
                                      <label className="block text-xs font-semibold text-gray-600 mb-1">ISBN</label>
                                      <input
                                        className="w-full p-2 border border-gray-200 rounded-lg text-sm bg-white font-mono uppercase focus:ring-2 focus:ring-indigo-400 outline-none"
                                        value={editBookForm.new_isbn}
                                        onChange={e => setEditBookForm({ ...editBookForm, new_isbn: e.target.value.toUpperCase() })}
                                      />
                                    </div>
                                    <div>
                                      <label className="block text-xs font-semibold text-gray-600 mb-1">
                                        Total Copies <span className="text-amber-600">(min {loaned} on loan)</span>
                                      </label>
                                      <input
                                        type="number"
                                        min={loaned}
                                        className="w-full p-2 border border-gray-200 rounded-lg text-sm bg-white font-bold focus:ring-2 focus:ring-indigo-400 outline-none"
                                        value={editBookForm.new_total_quantity}
                                        onChange={e => setEditBookForm({ ...editBookForm, new_total_quantity: Math.max(loaned, parseInt(e.target.value) || loaned) })}
                                      />
                                    </div>
                                  </div>
                                  <div className="flex gap-2 mt-3">
                                    <button
                                      onClick={handleUpdateBook}
                                      disabled={editBookLoading}
                                      className="flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-lg text-sm font-bold transition-all disabled:opacity-60"
                                    >
                                      <Save className="w-4 h-4" /> {editBookLoading ? "Saving…" : "Save Changes"}
                                    </button>
                                    <button
                                      onClick={() => setEditingIsbn(null)}
                                      className="px-4 py-2 bg-gray-100 hover:bg-gray-200 text-gray-700 rounded-lg text-sm font-semibold transition-all"
                                    >
                                      Cancel
                                    </button>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {activeTab === "BORROW" && (
            <BorrowDesk members={members} rawBooks={rawBooks} groupedInventory={groupedInventory} policySettings={policySettings} apiFetch={apiFetch} fetchData={fetchData} showMsg={showMsg} />
          )}

          {activeTab === "ADD_BOOK" && (
            <div className="max-w-2xl mx-auto bg-white p-8 rounded-2xl shadow-sm border border-gray-200">
              <h2 className="text-xl font-bold text-gray-800 mb-6 flex items-center"><PlusCircle className="mr-2 text-indigo-600" /> Catalog New Copies</h2>
              <form onSubmit={handleCreateBook} className="space-y-4">
                <div>
                  <label className="block text-sm font-semibold text-gray-700 mb-1">ISBN Reference</label>
                  <div className="relative"><Hash className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4" /><input className="w-full pl-9 p-3 border border-gray-200 rounded-xl bg-gray-50 focus:bg-white text-sm font-mono uppercase focus:ring-2 focus:ring-indigo-500 outline-none" required value={bookForm.isbn} onChange={e => handleIsbnLookup(e.target.value)} /></div>
                  {isbnExistsMsg && <p className="text-xs mt-1.5 text-amber-600 font-bold bg-amber-50 p-2 rounded">{isbnExistsMsg}</p>}
                </div>
                <div><label className="block text-sm font-semibold text-gray-700 mb-1">Book Title</label><input className="w-full p-3 border border-gray-200 rounded-xl bg-gray-50 focus:bg-white text-sm focus:ring-2 focus:ring-indigo-500 outline-none" required value={bookForm.title} onChange={e => setBookForm({ ...bookForm, title: e.target.value })} /></div>
                <div><label className="block text-sm font-semibold text-gray-700 mb-1">Author</label><input className="w-full p-3 border border-gray-200 rounded-xl bg-gray-50 focus:bg-white text-sm focus:ring-2 focus:ring-indigo-500 outline-none" required value={bookForm.author} onChange={e => setBookForm({ ...bookForm, author: e.target.value })} /></div>
                <div><label className="block text-sm font-semibold text-gray-700 mb-1">Quantity to Add</label><input type="number" min="1" className="w-full p-3 border border-gray-200 rounded-xl bg-gray-50 focus:bg-white text-sm font-bold focus:ring-2 focus:ring-indigo-500 outline-none" required value={bookForm.quantity} onChange={e => setBookForm({ ...bookForm, quantity: parseInt(e.target.value) || 1 })} /></div>
                <button type="submit" className="w-full bg-indigo-600 hover:bg-indigo-700 text-white py-3.5 rounded-xl font-bold mt-4 shadow-md">Save to Catalog</button>
              </form>
            </div>
          )}

          {activeTab === "ADMIN" && isAdmin && (
            <PolicyManager tiers={policyTiers} settings={policySettings} apiFetch={apiFetch} fetchData={fetchData} showMsg={showMsg} triggerBlacklistSync={triggerBlacklistSync} />
          )}

          {activeTab === "STAFF_MGMT" && isAdmin && (
            <StaffManagement showMsg={showMsg} />
          )}

        </div>
      </div>
    </div>
  );
}
