"use client"

import React, { useState, useEffect, useCallback } from "react"
import { useRouter } from "next/navigation"
import {
  Search,
  Landmark,
  Receipt,
  TrendingUp,
  FolderKanban,
  CreditCard,
  Loader2,
} from "lucide-react"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { FinlyAPI } from "@/lib/api/finly-api"
import { useI18n } from "@/components/i18n-context"
import { usePrivacy } from "@/components/privacy-context"
import { GlobalSearchResult } from "@/lib/types/finance"

interface GlobalSearchModalProps {
  isOpen: boolean
  onClose: () => void
}

export function GlobalSearchModal({ isOpen, onClose }: GlobalSearchModalProps) {
  const router = useRouter()
  const { t } = useI18n()
  const { formatAmount } = usePrivacy()
  const tg = t.globalSearch

  const [query, setQuery] = useState("")
  const [results, setResults] = useState<GlobalSearchResult | null>(null)
  const [isSearching, setIsSearching] = useState(false)

  useEffect(() => {
    if (!isOpen) {
      setQuery("")
      setResults(null)
    }
  }, [isOpen])

  useEffect(() => {
    const trimmed = query.trim()
    if (trimmed.length < 2) {
      setResults(null)
      setIsSearching(false)
      return
    }
    const timer = setTimeout(async () => {
      setIsSearching(true)
      try {
        const res = await FinlyAPI.globalSearch(trimmed)
        setResults(res)
      } catch {
        setResults(null)
      } finally {
        setIsSearching(false)
      }
    }, 220)
    return () => clearTimeout(timer)
  }, [query])

  const navigateTo = useCallback(
    (path: string) => {
      onClose()
      router.push(path)
    },
    [onClose, router]
  )

  const totalCount = results
    ? results.accounts.length +
      results.transactions.length +
      results.investments.length +
      results.projects.length +
      results.loans.length
    : 0

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="bg-[#09090B] border-white/10 text-zinc-100 sm:max-w-xl p-0 overflow-hidden gap-0">
        <DialogHeader className="sr-only">
          <DialogTitle>{tg.triggerLabel}</DialogTitle>
        </DialogHeader>
        <div className="flex items-center border-b border-white/10 px-4 py-3 gap-3">
          {isSearching ? (
            <Loader2 className="w-4 h-4 text-zinc-400 animate-spin shrink-0" />
          ) : (
            <Search className="w-4 h-4 text-zinc-400 shrink-0" />
          )}
          <Input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={tg.placeholder}
            className="border-0 bg-transparent p-0 h-auto text-sm text-zinc-100 placeholder:text-zinc-500 focus-visible:ring-0"
          />
          <kbd className="hidden sm:inline-flex text-[10px] font-mono text-zinc-500 border border-white/10 rounded px-1.5 py-0.5">
            ESC
          </kbd>
        </div>

        <div className="max-h-[420px] overflow-y-auto p-3 space-y-4">
          {query.trim().length < 2 ? (
            <p className="text-xs text-zinc-500 text-center py-8">{tg.minChars}</p>
          ) : !isSearching && totalCount === 0 ? (
            <p className="text-xs text-zinc-500 text-center py-8">{tg.noResults}</p>
          ) : (
            results && (
              <>
                {results.accounts.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500 px-2">
                      {tg.accounts}
                    </div>
                    {results.accounts.map((acc) => (
                      <button
                        key={acc.id}
                        type="button"
                        onClick={() => navigateTo("/patrimoine")}
                        className="w-full flex items-center justify-between px-2.5 py-2 rounded-md hover:bg-zinc-900 text-left transition-colors"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <Landmark className="w-4 h-4 text-zinc-400 shrink-0" />
                          <div className="truncate">
                            <div className="text-sm text-zinc-100 truncate">{acc.name}</div>
                            <div className="text-xs text-zinc-500 truncate">{acc.bank_name}</div>
                          </div>
                        </div>
                        <span className="text-sm font-mono text-zinc-200 shrink-0 ml-3">
                          {formatAmount(acc.balance)}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {results.transactions.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500 px-2">
                      {tg.transactions}
                    </div>
                    {results.transactions.map((tx) => (
                      <button
                        key={tx.id}
                        type="button"
                        onClick={() => navigateTo("/depenses")}
                        className="w-full flex items-center justify-between px-2.5 py-2 rounded-md hover:bg-zinc-900 text-left transition-colors"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <Receipt className="w-4 h-4 text-zinc-400 shrink-0" />
                          <div className="truncate">
                            <div className="text-sm text-zinc-100 truncate">
                              {tx.merchant_name || tx.raw_label}
                            </div>
                            <div className="text-xs text-zinc-500 truncate">
                              {tx.booking_date} · {tx.category || ""}
                            </div>
                          </div>
                        </div>
                        <span className="text-sm font-mono text-zinc-200 shrink-0 ml-3">
                          {formatAmount(tx.amount)}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {results.investments.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500 px-2">
                      {tg.investments}
                    </div>
                    {results.investments.map((inv) => {
                      const val =
                        inv.authoritative_value_eur ?? inv.quantity * inv.current_price
                      return (
                        <button
                          key={inv.id}
                          type="button"
                          onClick={() =>
                            navigateTo(inv.asset_type === "crypto" ? "/crypto" : "/bourse")
                          }
                          className="w-full flex items-center justify-between px-2.5 py-2 rounded-md hover:bg-zinc-900 text-left transition-colors"
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <TrendingUp className="w-4 h-4 text-zinc-400 shrink-0" />
                            <div className="truncate">
                              <div className="text-sm text-zinc-100 truncate">
                                {inv.symbol} · {inv.name}
                              </div>
                              <div className="text-xs text-zinc-500 truncate">
                                {inv.quantity}
                              </div>
                            </div>
                          </div>
                          <span className="text-sm font-mono text-zinc-200 shrink-0 ml-3">
                            {formatAmount(val)}
                          </span>
                        </button>
                      )
                    })}
                  </div>
                )}

                {results.projects.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500 px-2">
                      {tg.projects}
                    </div>
                    {results.projects.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        onClick={() => navigateTo("/projets")}
                        className="w-full flex items-center justify-between px-2.5 py-2 rounded-md hover:bg-zinc-900 text-left transition-colors"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <FolderKanban className="w-4 h-4 text-zinc-400 shrink-0" />
                          <span className="text-sm text-zinc-100 truncate">{p.name}</span>
                        </div>
                        <span className="text-sm font-mono text-zinc-200 shrink-0 ml-3">
                          {formatAmount(p.current_amount)} / {formatAmount(p.target_amount)}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {results.loans.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-500 px-2">
                      {tg.loans}
                    </div>
                    {results.loans.map((l) => (
                      <button
                        key={l.id}
                        type="button"
                        onClick={() => navigateTo("/patrimoine")}
                        className="w-full flex items-center justify-between px-2.5 py-2 rounded-md hover:bg-zinc-900 text-left transition-colors"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <CreditCard className="w-4 h-4 text-zinc-400 shrink-0" />
                          <div className="truncate">
                            <div className="text-sm text-zinc-100 truncate">{l.name}</div>
                            {l.lender_name && (
                              <div className="text-xs text-zinc-500 truncate">{l.lender_name}</div>
                            )}
                          </div>
                        </div>
                        <span className="text-sm font-mono text-zinc-200 shrink-0 ml-3">
                          {formatAmount(l.principal_amount)}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </>
            )
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
