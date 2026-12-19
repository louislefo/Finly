"use client"

import React, { useState, useEffect, useCallback } from "react"
import { Plus, RefreshCw, Trash2, Wallet } from "lucide-react"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { FinlyAPI } from "@/lib/api/finly-api"
import { useI18n } from "@/components/i18n-context"
import { usePrivacy } from "@/components/privacy-context"
import { CryptoWalletAddress } from "@/lib/types/finance"

const CHAIN_OPTIONS = [
  { value: "ethereum", label: "Ethereum / EVM Multi-Chain" },
  { value: "bitcoin", label: "Bitcoin" },
  { value: "solana", label: "Solana" },
  { value: "xrpl", label: "XRPL (XRP)" },
  { value: "arbitrum", label: "Arbitrum" },
  { value: "base", label: "Base" },
  { value: "polygon", label: "Polygon" },
  { value: "optimism", label: "Optimism" },
  { value: "hyperevm", label: "HyperEVM" },
]

function shortAddr(addr: string): string {
  if (addr.length <= 14) return addr
  return `${addr.slice(0, 6)}...${addr.slice(-6)}`
}

export function CryptoWalletsSection() {
  const { t } = useI18n()
  const { formatAmount, isPrivate } = usePrivacy()
  const tw = t.cryptoWallets

  const [addresses, setAddresses] = useState<CryptoWalletAddress[]>([])
  const [totalEur, setTotalEur] = useState<number>(0)
  const [zerionEnabled, setZerionEnabled] = useState<boolean>(false)
  const [isLoading, setIsLoading] = useState<boolean>(true)
  const [isSyncingAll, setIsSyncingAll] = useState<boolean>(false)
  const [syncingId, setSyncingId] = useState<string | null>(null)

  const [isAddOpen, setIsAddOpen] = useState<boolean>(false)
  const [label, setLabel] = useState<string>("")
  const [chain, setChain] = useState<string>("ethereum")
  const [address, setAddress] = useState<string>("")
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false)
  const [errorMsg, setErrorMsg] = useState<string>("")

  const loadWallets = useCallback(async () => {
    setIsLoading(true)
    try {
      const res = await FinlyAPI.getCryptoAddresses()
      setAddresses(res.addresses || [])
      setTotalEur(res.total_eur || 0)
      setZerionEnabled(Boolean(res.zerion_enabled))
    } catch {
      setAddresses([])
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadWallets()
  }, [loadWallets])

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!address.trim()) return
    setIsSubmitting(true)
    setErrorMsg("")
    try {
      await FinlyAPI.addCryptoAddress({
        label: label.trim() || `${chain.toUpperCase()} Wallet`,
        chain,
        address: address.trim(),
        sync_now: true,
      })
      setLabel("")
      setAddress("")
      setIsAddOpen(false)
      await loadWallets()
    } catch (err: any) {
      setErrorMsg(err?.message || "Error")
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleSyncAll = async () => {
    if (isSyncingAll) return
    setIsSyncingAll(true)
    try {
      await FinlyAPI.syncAllCryptoAddresses()
      await loadWallets()
    } catch {
      // Ignore
    } finally {
      setIsSyncingAll(false)
    }
  }

  const handleSyncOne = async (id: string) => {
    setSyncingId(id)
    try {
      await FinlyAPI.syncCryptoAddress(id)
      await loadWallets()
    } catch {
      // Ignore
    } finally {
      setSyncingId(null)
    }
  }

  const handleDelete = async (id: string) => {
    if (!confirm(tw.deleteConfirm)) return
    try {
      await FinlyAPI.deleteCryptoAddress(id)
      await loadWallets()
    } catch {
      // Ignore
    }
  }

  return (
    <Card className="bg-[#18181B] border-white/10">
      <CardHeader className="flex flex-row items-center justify-between gap-3 pb-3">
        <div className="flex items-center gap-3">
          <CardTitle className="text-base font-medium text-zinc-100 flex items-center gap-2">
            <Wallet className="w-4 h-4 text-zinc-400" />
            {tw.title}
          </CardTitle>
          <span className="text-sm font-mono text-zinc-300">
            {formatAmount(totalEur)}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <span className="hidden sm:inline-block text-[11px] font-mono text-zinc-500">
            {zerionEnabled ? tw.zerionActive : tw.keylessMode}
          </span>
          {addresses.length > 0 && (
            <Button
              variant="outline"
              size="sm"
              onClick={handleSyncAll}
              disabled={isSyncingAll}
              className="h-8 border-white/10 bg-zinc-900 text-zinc-200 hover:bg-zinc-800"
            >
              <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${isSyncingAll ? "animate-spin" : ""}`} />
              <span className="text-xs">{isSyncingAll ? tw.syncing : tw.syncAll}</span>
            </Button>
          )}
          <Button
            size="sm"
            onClick={() => setIsAddOpen(true)}
            className="h-8 bg-zinc-100 text-zinc-950 hover:bg-zinc-200"
          >
            <Plus className="w-3.5 h-3.5 mr-1.5" />
            <span className="text-xs">{tw.addWallet}</span>
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {isLoading ? (
          <div className="py-6 text-center text-xs text-zinc-500">{t.common.loading}</div>
        ) : addresses.length === 0 ? (
          <div className="py-6 text-center text-sm text-zinc-500">{tw.empty}</div>
        ) : (
          <div className="space-y-3">
            {addresses.map((w) => (
              <div
                key={w.id}
                className="rounded-lg border border-white/10 bg-[#09090B] p-3.5 space-y-3"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-zinc-100 truncate">{w.label}</span>
                      <span className="text-[11px] font-mono uppercase text-zinc-400">
                        {w.chain}
                      </span>
                    </div>
                    <div className="text-xs font-mono text-zinc-500 truncate">
                      {shortAddr(w.address)}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-sm font-mono text-zinc-100">
                      {formatAmount(w.total_eur)}
                    </span>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7 text-zinc-400 hover:text-zinc-100"
                      onClick={() => handleSyncOne(w.id)}
                      disabled={syncingId === w.id}
                    >
                      <RefreshCw className={`w-3.5 h-3.5 ${syncingId === w.id ? "animate-spin" : ""}`} />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-7 w-7 text-zinc-400 hover:text-red-400"
                      onClick={() => handleDelete(w.id)}
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </Button>
                  </div>
                </div>

                {w.holdings.length > 0 && (
                  <div className="divide-y divide-white/5 border-t border-white/5 pt-2">
                    {w.holdings.map((h) => (
                      <div
                        key={h.id}
                        className="flex items-center justify-between py-1.5 text-xs"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="font-mono font-semibold text-zinc-200">{h.symbol}</span>
                          <span className="text-zinc-500 truncate">{h.name}</span>
                        </div>
                        <div className="flex items-center gap-4 font-mono shrink-0">
                          <span className="text-zinc-400">
                            {isPrivate ? "•••" : Number(h.quantity).toFixed(4)}
                          </span>
                          <span className="text-zinc-100 w-24 text-right">
                            {formatAmount(h.value_eur)}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </CardContent>

      <Dialog open={isAddOpen} onOpenChange={setIsAddOpen}>
        <DialogContent className="bg-[#09090B] border-white/10 text-zinc-100 sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{tw.addWallet}</DialogTitle>
          </DialogHeader>
          <form onSubmit={handleAdd} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs text-zinc-400">{tw.label}</label>
              <Input
                value={label}
                onChange={(e) => setLabel(e.target.value)}
                placeholder={tw.labelPlaceholder}
                className="bg-zinc-900 border-white/10 text-zinc-100"
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-zinc-400">{tw.chain}</label>
              <Select value={chain} onValueChange={(v) => { if (v) setChain(v) }}>
                <SelectTrigger className="bg-zinc-900 border-white/10 text-zinc-100">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-[#18181B] border-white/10 text-zinc-100">
                  {CHAIN_OPTIONS.map((opt) => (
                    <SelectItem key={opt.value} value={opt.value}>
                      {opt.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs text-zinc-400">{tw.address}</label>
              <Input
                required
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                placeholder={tw.addressPlaceholder}
                className="bg-zinc-900 border-white/10 text-zinc-100 font-mono text-xs"
              />
            </div>
            {errorMsg && (
              <p className="text-xs text-red-400">{errorMsg}</p>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setIsAddOpen(false)}
                className="border-white/10 bg-zinc-900 text-zinc-200"
              >
                {tw.cancel}
              </Button>
              <Button
                type="submit"
                disabled={isSubmitting}
                className="bg-zinc-100 text-zinc-950 hover:bg-zinc-200"
              >
                {isSubmitting ? tw.syncing : tw.addSubmit}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  )
}
