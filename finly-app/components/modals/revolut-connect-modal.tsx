"use client"

import React, { useState, useEffect, useCallback } from "react"
import { RefreshCw, Unplug, CheckCircle2, AlertCircle, Monitor } from "lucide-react"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { FinlyAPI } from "@/lib/api/finly-api"
import { useI18n } from "@/components/i18n-context"
import { RevolutStatus } from "@/lib/types/finance"

interface RevolutConnectModalProps {
  isOpen: boolean
  onClose: () => void
  onSynced?: () => void
}

export function RevolutConnectModal({ isOpen, onClose, onSynced }: RevolutConnectModalProps) {
  const { t } = useI18n()
  const tr = t.revolut

  const [status, setStatus] = useState<RevolutStatus | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [isWorking, setIsWorking] = useState(false)
  const [message, setMessage] = useState<string>("")
  const [error, setError] = useState<string>("")

  const refreshStatus = useCallback(async () => {
    setIsLoading(true)
    try {
      const s = await FinlyAPI.getRevolutStatus()
      setStatus(s)
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (isOpen) {
      setMessage("")
      setError("")
      refreshStatus()
    }
  }, [isOpen, refreshStatus])

  const handleConnect = async () => {
    setIsWorking(true)
    setError("")
    setMessage(tr.waiting2fa)
    try {
      const res = await FinlyAPI.connectRevolut()
      if (res.status === "connected") {
        setMessage(tr.syncSuccess)
        await refreshStatus()
        onSynced?.()
      } else {
        setError(res.detail || tr.sessionExpired)
      }
    } catch (err: any) {
      setError(err?.message || "Error")
      setMessage("")
    } finally {
      setIsWorking(false)
    }
  }

  const handleSync = async () => {
    setIsWorking(true)
    setError("")
    setMessage("")
    try {
      const res = await FinlyAPI.syncRevolut()
      if (res.status === "ok") {
        setMessage(tr.syncSuccess)
        await refreshStatus()
        onSynced?.()
      } else {
        setError(res.detail || tr.sessionExpired)
        await refreshStatus()
      }
    } catch (err: any) {
      setError(err?.message || "Error")
    } finally {
      setIsWorking(false)
    }
  }

  const handleDisconnect = async () => {
    setIsWorking(true)
    setError("")
    try {
      await FinlyAPI.disconnectRevolut()
      await refreshStatus()
      onSynced?.()
    } catch (err: any) {
      setError(err?.message || "Error")
    } finally {
      setIsWorking(false)
    }
  }

  const cooldownMin = status ? Math.ceil(status.cooldown_remaining_seconds / 60) : 0

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="bg-[#09090B] border-white/10 text-zinc-100 sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Monitor className="w-4 h-4 text-zinc-400" />
            {tr.title}
          </DialogTitle>
        </DialogHeader>

        {isLoading || !status ? (
          <div className="py-8 flex items-center justify-center text-xs text-zinc-500">
            <RefreshCw className="w-4 h-4 animate-spin mr-2" />
            {t.common.loading}
          </div>
        ) : !status.is_desktop ? (
          <div className="rounded-lg border border-white/10 bg-[#18181B] p-4 text-sm text-zinc-400">
            {tr.desktopOnly}
          </div>
        ) : !status.patchright_installed ? (
          <div className="rounded-lg border border-white/10 bg-[#18181B] p-4 space-y-2">
            <p className="text-xs text-zinc-300">{tr.installHint}</p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="rounded-lg border border-white/10 bg-[#18181B] p-4 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm">
                {status.connected ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-500" />
                ) : (
                  <AlertCircle className="w-4 h-4 text-zinc-500" />
                )}
                <span>
                  {status.connected
                    ? tr.connected
                    : status.status === "reconnect_required"
                    ? tr.sessionExpired
                    : tr.disconnected}
                </span>
              </div>
              {status.connected && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={handleDisconnect}
                  disabled={isWorking}
                  className="text-zinc-400 hover:text-red-400 h-7 px-2"
                >
                  <Unplug className="w-3.5 h-3.5 mr-1" />
                  <span className="text-xs">{tr.disconnect}</span>
                </Button>
              )}
            </div>

            {cooldownMin > 0 && (
              <p className="text-xs text-zinc-400">
                {tr.cooldownNotice} {cooldownMin} min.
              </p>
            )}

            {message && <p className="text-xs text-emerald-400">{message}</p>}
            {error && <p className="text-xs text-red-400">{error}</p>}

            <div className="flex justify-end gap-2">
              {status.connected ? (
                <>
                  <Button
                    variant="outline"
                    onClick={handleConnect}
                    disabled={isWorking}
                    className="border-white/10 bg-zinc-900 text-zinc-200"
                  >
                    {tr.reconnect}
                  </Button>
                  <Button
                    onClick={handleSync}
                    disabled={isWorking || cooldownMin > 0}
                    className="bg-zinc-100 text-zinc-950 hover:bg-zinc-200"
                  >
                    <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${isWorking ? "animate-spin" : ""}`} />
                    {tr.syncNow}
                  </Button>
                </>
              ) : (
                <Button
                  onClick={handleConnect}
                  disabled={isWorking}
                  className="bg-zinc-100 text-zinc-950 hover:bg-zinc-200"
                >
                  {isWorking ? (
                    <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
                  ) : null}
                  {tr.connect}
                </Button>
              )}
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
