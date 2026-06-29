"use client";
import React, { useState, useMemo } from 'react';
import { Trash2, ShoppingCart, CheckCircle, Search, BookOpen, MinusCircle, PlusCircle } from 'lucide-react';

type CartEntry = {
  isbn: string;
  title: string;
  author: string;
  quantity: number;
};

export default function BorrowDesk({ members, rawBooks, groupedInventory, policySettings, apiFetch, fetchData, showMsg }: any) {
  const [selectedBookId, setSelectedBookId] = useState('');
  const [cart, setCart] = useState<CartEntry[]>([]);
  const [lendSearchQuery, setLendSearchQuery] = useState("");
  const [selectedLendMember, setSelectedLendMember] = useState<any | null>(null);

  const maxCopiesPerTitle: number = useMemo(() => {
    const s = (policySettings || []).find((p: any) => p.setting_key === "max_copies_per_title");
    return s ? Math.max(1, parseInt(String(s.setting_value))) : 1;
  }, [policySettings]);

  const filteredLendMembers = lendSearchQuery.trim() === "" ? [] : members.filter((m: any) =>
    m.name.toLowerCase().includes(lendSearchQuery.toLowerCase()) || String(m.member_code).includes(lendSearchQuery)
  );

  // One entry per ISBN showing available copies count
  const uniqueAvailableBooks = useMemo(() => {
    const seenIsbns = new Set<string>();
    const result: any[] = [];
    rawBooks.forEach((b: any) => {
      if (b.is_available) {
        const normIsbn = b.isbn.trim().toUpperCase();
        if (!seenIsbns.has(normIsbn)) {
          const matchItem = groupedInventory.find((item: any) => item.isbn.trim().toUpperCase() === normIsbn);
          const copyCount = matchItem ? matchItem.available_copies : 0;
          if (copyCount > 0) {
            seenIsbns.add(normIsbn);
            result.push({ ...b, available_copies_count: copyCount, normIsbn });
          }
        }
      }
    });
    return result;
  }, [rawBooks, groupedInventory]);

  // Available physical copies for a given ISBN (not yet in the cart's committed slots)
  const availableForIsbn = (isbn: string): number => {
    const normIsbn = isbn.trim().toUpperCase();
    return rawBooks.filter((b: any) => b.isbn.trim().toUpperCase() === normIsbn && b.is_available).length;
  };

  const addOrIncrement = () => {
    if (!selectedBookId) return;
    const book = rawBooks.find((b: any) => b.id === parseInt(selectedBookId));
    if (!book) return;
    const normIsbn = book.isbn.trim().toUpperCase();
    const existing = cart.find(c => c.isbn === normIsbn);

    if (existing) {
      // Already in cart — try to increment
      const avail = availableForIsbn(normIsbn);
      if (existing.quantity >= maxCopiesPerTitle) {
        showMsg(`Policy: max ${maxCopiesPerTitle} cop${maxCopiesPerTitle !== 1 ? "ies" : "y"} of the same title per member.`, "error");
        return;
      }
      if (existing.quantity >= avail) {
        showMsg(`No more copies available for "${book.title}".`, "error");
        return;
      }
      setCart(cart.map(c => c.isbn === normIsbn ? { ...c, quantity: c.quantity + 1 } : c));
    } else {
      // New entry
      setCart([...cart, { isbn: normIsbn, title: book.title, author: book.author, quantity: 1 }]);
    }
    setSelectedBookId('');
  };

  const changeQty = (isbn: string, delta: number) => {
    setCart(prev =>
      prev
        .map(c => c.isbn === isbn ? { ...c, quantity: c.quantity + delta } : c)
        .filter(c => c.quantity > 0)
    );
  };

  const removeFromCart = (isbn: string) => setCart(cart.filter(c => c.isbn !== isbn));

  const handleConfirmCheckout = async () => {
    if (cart.length === 0 || !selectedLendMember) return;
    try {
      let totalCheckedOut = 0;
      for (const entry of cart) {
        // Resolve physical copy IDs for this ISBN at checkout time
        const copies = rawBooks.filter((b: any) =>
          b.isbn.trim().toUpperCase() === entry.isbn && b.is_available
        ).slice(0, entry.quantity);

        if (copies.length < entry.quantity) {
          throw new Error(`Only ${copies.length} cop${copies.length !== 1 ? "ies" : "y"} of "${entry.title}" available — checkout aborted.`);
        }

        for (const book of copies) {
          const res = await apiFetch("/loans/borrow", {
            method: "POST",
            body: JSON.stringify({ member_id: selectedLendMember.id, book_id: book.id }),
          });
          if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || `Failed to checkout "${entry.title}"`);
          }
          totalCheckedOut++;
        }
      }
      showMsg(`Successfully checked out ${totalCheckedOut} book${totalCheckedOut !== 1 ? "s" : ""}!`, "success");
      setCart([]);
      setSelectedLendMember(null);
      setLendSearchQuery("");
      fetchData();
    } catch (e: any) {
      showMsg(e.message, "error");
    }
  };

  const totalBooks = cart.reduce((sum, c) => sum + c.quantity, 0);

  return (
    <div className="bg-white p-6 md:p-8 rounded-2xl shadow-sm border border-gray-200">
      <div className="flex items-center gap-3 mb-6 border-b border-gray-100 pb-4">
        <div className="bg-green-100 p-2 rounded-lg"><ShoppingCart className="text-green-600 w-6 h-6" /></div>
        <div>
          <h2 className="text-xl font-bold text-gray-800">Lend Circulation Desk</h2>
          <p className="text-sm text-gray-500">Validate borrowing rules and execute bulk physical copy checkouts.</p>
        </div>
        <div className="ml-auto bg-blue-50 text-blue-700 text-xs font-bold px-3 py-1.5 rounded-xl border border-blue-100 flex-shrink-0">
          Max {maxCopiesPerTitle} cop{maxCopiesPerTitle !== 1 ? "ies" : "y"} / title / member
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 lg:gap-8 mb-6">
        {/* Member selector */}
        <div className="relative">
          <label className="block text-sm font-semibold text-gray-700 mb-2">1. Select Member</label>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4" />
            <input type="text" placeholder="Type Name or 6-digit code…"
              className="w-full pl-9 pr-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl text-sm focus:bg-white focus:ring-2 focus:ring-green-500 outline-none"
              value={lendSearchQuery}
              onChange={e => { setLendSearchQuery(e.target.value); setSelectedLendMember(null); }} />
          </div>
          {filteredLendMembers.length > 0 && !selectedLendMember && (
            <div className="absolute z-20 left-0 right-0 mt-2 bg-white border border-gray-200 rounded-xl shadow-lg max-h-48 overflow-y-auto">
              {filteredLendMembers.map((m: any) => (
                <div key={m.id} className="px-4 py-3 cursor-pointer border-b border-gray-50 hover:bg-gray-50 flex justify-between items-center"
                  onClick={() => { setSelectedLendMember(m); setLendSearchQuery(`${m.name} (${m.member_code})`); }}>
                  <span className="font-semibold text-gray-800 text-sm flex gap-2">
                    {m.is_blacklisted && <span className="bg-red-100 text-red-700 text-xs px-1 rounded">SUSPENDED</span>}
                    {m.name}
                  </span>
                  <span className="bg-green-50 text-green-700 font-bold px-2 py-1 rounded-md text-xs">{m.member_code}</span>
                </div>
              ))}
            </div>
          )}
          {selectedLendMember && (
            <div className={`mt-3 text-sm font-semibold border px-4 py-2 rounded-lg flex justify-between items-center ${selectedLendMember.is_blacklisted ? 'bg-red-50 border-red-200 text-red-700' : 'bg-green-50 border-green-200 text-green-700'}`}>
              <div className="flex items-center gap-2"><CheckCircle className="w-4 h-4" /> {selectedLendMember.name} (ID: {selectedLendMember.member_code})</div>
              {selectedLendMember.is_blacklisted && <span className="text-xs uppercase bg-red-600 text-white px-2 py-1 rounded">Blacklisted</span>}
            </div>
          )}
        </div>

        {/* Book selector */}
        <div>
          <label className="block text-sm font-semibold text-gray-700 mb-2">2. Add Book to Selection</label>
          <div className="flex gap-2">
            <div className="relative flex-1">
              <BookOpen className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 w-4 h-4" />
              <select className="w-full pl-9 pr-4 py-2.5 bg-gray-50 border border-gray-200 rounded-xl text-sm focus:ring-2 focus:ring-green-500 outline-none"
                value={selectedBookId} onChange={e => setSelectedBookId(e.target.value)}>
                <option value="">-- Choose Available Title --</option>
                {uniqueAvailableBooks.map(b => {
                  const normIsbn = b.isbn.trim().toUpperCase();
                  const inCart = cart.find(c => c.isbn === normIsbn);
                  const label = inCart
                    ? `${b.title} — ${b.isbn} (${b.available_copies_count} avail · ${inCart.quantity} in cart)`
                    : `${b.title} — ${b.isbn} (${b.available_copies_count} avail)`;
                  return <option key={b.id} value={b.id}>{label}</option>;
                })}
              </select>
            </div>
            <button onClick={addOrIncrement} disabled={!selectedBookId}
              className={`px-5 py-2.5 rounded-xl text-sm font-bold transition-all ${!selectedBookId ? 'bg-gray-200 text-gray-400 cursor-not-allowed' : 'bg-green-600 text-white hover:bg-green-700'}`}>
              {selectedBookId && cart.find(c => c.isbn === rawBooks.find((b: any) => b.id === parseInt(selectedBookId))?.isbn?.trim().toUpperCase()) ? '+ Add Copy' : '+ Add'}
            </button>
          </div>
        </div>
      </div>

      {/* Selection table */}
      {cart.length > 0 && (
        <div className="mt-8 border border-gray-100 bg-gray-50/50 rounded-2xl p-6">
          <h3 className="text-base font-bold text-gray-800 mb-4 flex items-center gap-2">
            Selection
            <span className="bg-gray-200 text-gray-700 px-2 py-0.5 rounded-full text-xs">{cart.length} title{cart.length !== 1 ? "s" : ""}</span>
            <span className="bg-green-100 text-green-700 px-2 py-0.5 rounded-full text-xs">{totalBooks} book{totalBooks !== 1 ? "s" : ""} total</span>
          </h3>

          {/* Table header */}
          <div className="grid grid-cols-12 gap-3 px-3.5 pb-2 border-b border-gray-200 text-xs font-bold text-gray-500 uppercase tracking-wide">
            <div className="col-span-1">#</div>
            <div className="col-span-4">Title</div>
            <div className="col-span-3">Author</div>
            <div className="col-span-2">ISBN</div>
            <div className="col-span-1 text-center">Copies</div>
            <div className="col-span-1"></div>
          </div>

          <div className="space-y-2 mt-2 mb-6">
            {cart.map((entry, index) => {
              const avail = availableForIsbn(entry.isbn);
              const canIncrease = entry.quantity < maxCopiesPerTitle && entry.quantity < avail;
              return (
                <div key={entry.isbn} className="grid grid-cols-12 gap-3 items-center p-3.5 bg-white rounded-xl border border-gray-200">
                  <div className="col-span-1 font-bold text-gray-400 text-sm">{index + 1}.</div>
                  <div className="col-span-4 font-bold text-gray-900 text-sm truncate">{entry.title}</div>
                  <div className="col-span-3 text-gray-500 text-sm truncate">{entry.author}</div>
                  <div className="col-span-2 text-gray-400 font-mono text-xs truncate">{entry.isbn}</div>
                  {/* Editable copies count */}
                  <div className="col-span-1 flex items-center justify-center gap-1">
                    <button onClick={() => changeQty(entry.isbn, -1)} disabled={entry.quantity <= 1}
                      className="text-gray-400 hover:text-red-600 disabled:opacity-25 transition-colors">
                      <MinusCircle className="w-4 h-4" />
                    </button>
                    <span className="w-5 text-center font-bold text-gray-800 text-sm">{entry.quantity}</span>
                    <button onClick={() => changeQty(entry.isbn, 1)} disabled={!canIncrease}
                      className="text-gray-400 hover:text-green-600 disabled:opacity-25 transition-colors">
                      <PlusCircle className="w-4 h-4" />
                    </button>
                  </div>
                  <div className="col-span-1 flex justify-end">
                    <button onClick={() => removeFromCart(entry.isbn)}
                      className="bg-red-50 text-red-600 hover:bg-red-100 p-1.5 rounded-full">
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <button onClick={handleConfirmCheckout} disabled={!selectedLendMember || selectedLendMember.is_blacklisted}
            className={`w-full flex justify-center items-center gap-2 py-3.5 rounded-xl font-bold text-base transition-all ${(!selectedLendMember || selectedLendMember.is_blacklisted) ? 'bg-gray-300 text-gray-500 cursor-not-allowed' : 'bg-emerald-600 text-white hover:bg-emerald-700 hover:shadow-lg'}`}>
            <CheckCircle className="w-5 h-5" /> Confirm Checkout — {totalBooks} Book{totalBooks !== 1 ? "s" : ""}
          </button>
        </div>
      )}
    </div>
  );
}
