"use client"

import React, { useEffect, useMemo, useState } from "react"
import { Check, Copy, Key, Plus, Terminal, Trash2 } from "lucide-react"
import { useI18n } from "@/components/i18n-context"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  McpAPI,
  McpApiKeyCreated,
  McpApiKeyItem,
  McpEndpointMetadata,
  McpStatus,
} from "@/lib/api/mcp-api"

export function McpSettings() {
  const { t, language } = useI18n()

  const [statusData, setStatusData] = useState<McpStatus | null>(null)
  const [keys, setKeys] = useState<McpApiKeyItem[]>([])
  const [endpoints, setEndpoints] = useState<McpEndpointMetadata[]>([])
  const [isLoading, setIsLoading] = useState(true)

  const [newKeyName, setNewKeyName] = useState("")
  const [newKeyScope, setNewKeyScope] = useState<"read_write" | "read">("read_write")
  const [isCreating, setIsCreating] = useState(false)
  const [createdKey, setCreatedKey] = useState<McpApiKeyCreated | null>(null)
  const [revokingId, setRevokingId] = useState<string | null>(null)
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  const mcpEndpointUrl = useMemo(() => {
    if (typeof window === "undefined") return "http://127.0.0.1:8000/api/v1/mcp"
    const apiBase = process.env.NEXT_PUBLIC_API_URL || "/api/v1"
    if (apiBase.startsWith("http://") || apiBase.startsWith("https://")) {
      return `${apiBase.replace(/\/$/, "")}/mcp`
    }
    return `${window.location.origin}${apiBase.replace(/\/$/, "")}/mcp`
  }, [])

  const loadData = async () => {
    setIsLoading(true)
    setErrorMsg(null)
    try {
      const [statusRes, keysRes, endpointsRes] = await Promise.all([
        McpAPI.getStatus(),
        McpAPI.listKeys(),
        McpAPI.getEndpoints(),
      ])
      setStatusData(statusRes)
      setKeys(keysRes)
      setEndpoints(endpointsRes.endpoints || [])
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : t.common.error)
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    loadData()
  }, [])

  const handleCopy = async (id: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value)
      setCopiedId(id)
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 2000)
    } catch {
      // Clipboard fallback ignored
    }
  }

  const handleCreateKey = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newKeyName.trim()) return
    setIsCreating(true)
    setErrorMsg(null)
    try {
      const created = await McpAPI.createKey(newKeyName.trim(), newKeyScope)
      setCreatedKey(created)
      setNewKeyName("")
      setKeys((prev) => [created, ...prev])
      setStatusData((prev) =>
        prev ? { ...prev, active_keys_count: prev.active_keys_count + 1 } : prev
      )
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : t.common.error)
    } finally {
      setIsCreating(false)
    }
  }

  const handleRevokeKey = async (keyId: string) => {
    setRevokingId(keyId)
    setErrorMsg(null)
    try {
      await McpAPI.revokeKey(keyId)
      setKeys((prev) => prev.filter((k) => k.id !== keyId))
      if (createdKey?.id === keyId) {
        setCreatedKey(null)
      }
      setStatusData((prev) =>
        prev
          ? { ...prev, active_keys_count: Math.max(0, prev.active_keys_count - 1) }
          : prev
      )
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : t.common.error)
    } finally {
      setRevokingId(null)
    }
  }

  const formatDate = (iso: string | null) => {
    if (!iso) return t.mcp.neverUsed
    try {
      return new Date(iso).toLocaleString(language === "fr" ? "fr-FR" : "en-US", {
        dateStyle: "medium",
        timeStyle: "short",
      })
    } catch {
      return iso
    }
  }

  const runtimeLabel = useMemo(() => {
    if (!statusData) return t.mcp.modeLocal
    if (statusData.runtime_mode === "hosted") return t.mcp.modeHosted
    if (statusData.runtime_mode === "desktop") return t.mcp.modeDesktop
    return t.mcp.modeLocal
  }, [statusData, t.mcp])

  const tokenPlaceholder = createdKey?.api_key || "fnl_mcp_YOUR_API_KEY"

  const httpConfigSnippet = useMemo(
    () =>
      JSON.stringify(
        {
          mcpServers: {
            finly: {
              url: mcpEndpointUrl,
              headers: {
                Authorization: `Bearer ${tokenPlaceholder}`,
              },
            },
          },
        },
        null,
        2
      ),
    [mcpEndpointUrl, tokenPlaceholder]
  )

  const stdioConfigSnippet = useMemo(
    () =>
      JSON.stringify(
        {
          mcpServers: {
            finly: {
              command: "python",
              args: ["-m", "app.mcp.server"],
              cwd: "/path/to/Finly/backend",
            },
          },
        },
        null,
        2
      ),
    []
  )

  return (
    <div className="flex flex-col gap-6 max-w-3xl">
      {errorMsg && (
        <div className="p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
          {errorMsg}
        </div>
      )}

      {/* Card 1: Endpoint & Status */}
      <Card className="border-white/10 bg-[#18181B] rounded-2xl">
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-4">
          <CardTitle className="text-base font-semibold text-white">
            {t.mcp.title}
          </CardTitle>
          <div className="flex items-center gap-2">
            <Badge
              variant="outline"
              className="border-white/10 bg-zinc-900 text-zinc-300 text-xs font-medium"
            >
              {runtimeLabel}
            </Badge>
            <Badge className="bg-emerald-500/15 text-emerald-400 border border-emerald-500/25 text-xs font-medium hover:bg-emerald-500/15">
              {t.mcp.statusActive}
            </Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-zinc-400">
              {t.mcp.endpointUrl}
            </label>
            <div className="flex items-center gap-2">
              <Input
                readOnly
                value={mcpEndpointUrl}
                className="bg-[#09090B] border-white/10 text-zinc-200 font-mono text-xs"
              />
              <Button
                type="button"
                variant="outline"
                size="icon"
                onClick={() => handleCopy("endpoint-url", mcpEndpointUrl)}
                className="shrink-0 border-white/10 bg-[#09090B] hover:bg-zinc-800 text-zinc-300"
                aria-label={t.common.copy}
              >
                {copiedId === "endpoint-url" ? (
                  <Check className="w-4 h-4 text-emerald-400" />
                ) : (
                  <Copy className="w-4 h-4" />
                )}
              </Button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-1">
            <div className="rounded-xl bg-[#09090B] border border-white/10 p-3">
              <div className="text-[11px] text-zinc-500">{t.mcp.toolsLabel}</div>
              <div className="text-lg font-semibold text-white mt-0.5 tabular-nums">
                {statusData ? statusData.tools_count : 2}
              </div>
            </div>
            <div className="rounded-xl bg-[#09090B] border border-white/10 p-3">
              <div className="text-[11px] text-zinc-500">{t.mcp.endpointsLabel}</div>
              <div className="text-lg font-semibold text-white mt-0.5 tabular-nums">
                {statusData ? statusData.endpoints_count : endpoints.length}
              </div>
            </div>
            <div className="rounded-xl bg-[#09090B] border border-white/10 p-3 col-span-2 sm:col-span-1">
              <div className="text-[11px] text-zinc-500">{t.mcp.apiKeysTitle}</div>
              <div className="text-lg font-semibold text-white mt-0.5 tabular-nums">
                {keys.length}
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Card 2: API Keys */}
      <Card className="border-white/10 bg-[#18181B] rounded-2xl">
        <CardHeader className="pb-4">
          <CardTitle className="text-base font-semibold text-white">
            {t.mcp.apiKeysTitle}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <form onSubmit={handleCreateKey} className="flex flex-col sm:flex-row gap-2.5">
            <Input
              value={newKeyName}
              onChange={(e) => setNewKeyName(e.target.value)}
              placeholder={t.mcp.keyNamePlaceholder}
              className="bg-[#09090B] border-white/10 text-white placeholder:text-zinc-500 flex-1"
            />
            <Select
              value={newKeyScope}
              onValueChange={(v) => setNewKeyScope(v as "read_write" | "read")}
            >
              <SelectTrigger className="w-full sm:w-44 bg-[#09090B] border-white/10 text-zinc-200">
                <SelectValue />
              </SelectTrigger>
              <SelectContent className="bg-[#18181B] border-white/10 text-zinc-200">
                <SelectItem value="read_write">{t.mcp.scopeReadWrite}</SelectItem>
                <SelectItem value="read">{t.mcp.scopeReadOnly}</SelectItem>
              </SelectContent>
            </Select>
            <Button
              type="submit"
              disabled={isCreating || !newKeyName.trim()}
              className="bg-white text-zinc-950 hover:bg-zinc-200 font-medium shrink-0"
            >
              <Plus className="w-4 h-4 mr-1.5" />
              {isCreating ? t.mcp.generating : t.mcp.generateKey}
            </Button>
          </form>

          {createdKey && (
            <div className="rounded-xl bg-emerald-500/10 border border-emerald-500/25 p-3.5 space-y-2">
              <div className="text-xs font-medium text-emerald-300">
                {t.mcp.newKeyNotice}
              </div>
              <div className="flex items-center gap-2">
                <Input
                  readOnly
                  value={createdKey.api_key}
                  className="bg-[#09090B] border-emerald-500/30 text-emerald-200 font-mono text-xs"
                />
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  onClick={() => handleCopy("new-key", createdKey.api_key)}
                  className="shrink-0 border-emerald-500/30 bg-[#09090B] hover:bg-zinc-800 text-emerald-300"
                  aria-label={t.common.copy}
                >
                  {copiedId === "new-key" ? (
                    <Check className="w-4 h-4 text-emerald-400" />
                  ) : (
                    <Copy className="w-4 h-4" />
                  )}
                </Button>
              </div>
            </div>
          )}

          {isLoading ? (
            <div className="text-xs text-zinc-500 py-4">{t.common.loading}</div>
          ) : keys.length === 0 ? (
            <div className="text-xs text-zinc-500 py-4">{t.mcp.noKeys}</div>
          ) : (
            <div className="divide-y divide-white/5 border border-white/10 rounded-xl bg-[#09090B]">
              {keys.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3.5"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Key className="w-3.5 h-3.5 text-zinc-400 shrink-0" />
                      <span className="text-sm font-medium text-white truncate">
                        {item.name}
                      </span>
                      <Badge
                        variant="outline"
                        className="border-white/10 bg-zinc-900 text-zinc-300 text-[11px]"
                      >
                        {item.scope === "read_write"
                          ? t.mcp.scopeReadWrite
                          : t.mcp.scopeReadOnly}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-3 text-[11px] text-zinc-500 font-mono">
                      <span>{item.key_prefix}...</span>
                      <span className="font-sans">
                        {t.mcp.lastUsed}: {formatDate(item.last_used_at)}
                      </span>
                    </div>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    disabled={revokingId === item.id}
                    onClick={() => handleRevokeKey(item.id)}
                    className="text-rose-400 hover:text-rose-300 hover:bg-rose-500/10 self-end sm:self-center"
                  >
                    <Trash2 className="w-3.5 h-3.5 mr-1.5" />
                    {t.mcp.revoke}
                  </Button>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Card 3: Client Configuration */}
      <Card className="border-white/10 bg-[#18181B] rounded-2xl">
        <CardHeader className="pb-4">
          <CardTitle className="text-base font-semibold text-white">
            {t.mcp.clientConfigTitle}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Tabs defaultValue="http" className="w-full">
            <TabsList className="bg-[#09090B] border border-white/10">
              <TabsTrigger value="http" className="text-xs">
                {t.mcp.tabHttp}
              </TabsTrigger>
              <TabsTrigger value="stdio" className="text-xs">
                {t.mcp.tabStdio}
              </TabsTrigger>
            </TabsList>

            <TabsContent value="http" className="mt-3">
              <div className="relative rounded-xl bg-[#09090B] border border-white/10 p-3.5">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => handleCopy("cfg-http", httpConfigSnippet)}
                  className="absolute top-2.5 right-2.5 h-7 px-2.5 text-xs text-zinc-400 hover:text-white"
                >
                  {copiedId === "cfg-http" ? (
                    <>
                      <Check className="w-3.5 h-3.5 mr-1 text-emerald-400" />
                      {t.common.copied}
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5 mr-1" />
                      {t.common.copy}
                    </>
                  )}
                </Button>
                <pre className="text-xs font-mono text-zinc-300 overflow-x-auto pr-20">
                  {httpConfigSnippet}
                </pre>
              </div>
            </TabsContent>

            <TabsContent value="stdio" className="mt-3">
              <div className="relative rounded-xl bg-[#09090B] border border-white/10 p-3.5">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => handleCopy("cfg-stdio", stdioConfigSnippet)}
                  className="absolute top-2.5 right-2.5 h-7 px-2.5 text-xs text-zinc-400 hover:text-white"
                >
                  {copiedId === "cfg-stdio" ? (
                    <>
                      <Check className="w-3.5 h-3.5 mr-1 text-emerald-400" />
                      {t.common.copied}
                    </>
                  ) : (
                    <>
                      <Copy className="w-3.5 h-3.5 mr-1" />
                      {t.common.copy}
                    </>
                  )}
                </Button>
                <pre className="text-xs font-mono text-zinc-300 overflow-x-auto pr-20">
                  {stdioConfigSnippet}
                </pre>
              </div>
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>

      {/* Card 4: Registered Endpoints Reference */}
      <Card className="border-white/10 bg-[#18181B] rounded-2xl">
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-4">
          <CardTitle className="text-base font-semibold text-white">
            {t.mcp.endpointsTitle}
          </CardTitle>
          <span className="text-xs font-mono text-zinc-500">
            list_endpoints / execute_endpoint
          </span>
        </CardHeader>
        <CardContent>
          <div className="divide-y divide-white/5 border border-white/10 rounded-xl bg-[#09090B] max-h-80 overflow-y-auto">
            {endpoints.map((ep) => (
              <div
                key={ep.name}
                className="flex items-center justify-between gap-3 px-3.5 py-2.5"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Terminal className="w-3.5 h-3.5 text-zinc-500 shrink-0" />
                  <span className="text-xs font-mono text-zinc-200 truncate">
                    {ep.name}
                  </span>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-[11px] text-zinc-500 hidden sm:inline">
                    {ep.category}
                  </span>
                  <Badge
                    variant="outline"
                    className={
                      ep.access === "write"
                        ? "border-amber-500/30 bg-amber-500/10 text-amber-300 text-[10px]"
                        : "border-white/10 bg-zinc-900 text-zinc-400 text-[10px]"
                    }
                  >
                    {ep.access === "write" ? t.mcp.accessWrite : t.mcp.accessRead}
                  </Badge>
                </div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  )
}
