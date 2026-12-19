"use client"

import React, { useState, useEffect, useCallback } from "react"
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts"
import { Camera, RefreshCw } from "lucide-react"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { FinlyAPI } from "@/lib/api/finly-api"
import { useI18n } from "@/components/i18n-context"
import { usePrivacy } from "@/components/privacy-context"
import { NetWorthSnapshot } from "@/lib/types/finance"

type SnapshotRange = "1M" | "3M" | "6M" | "1Y" | "ALL"

export function NetWorthHistoryCard() {
  const { t } = useI18n()
  const { formatAmount, isPrivate } = usePrivacy()
  const ts = t.snapshots

  const [range, setRange] = useState<SnapshotRange>("ALL")
  const [snapshots, setSnapshots] = useState<NetWorthSnapshot[]>([])
  const [isLoading, setIsLoading] = useState<boolean>(true)
  const [isCapturing, setIsCapturing] = useState<boolean>(false)

  const loadSnapshots = useCallback(async (selectedRange: SnapshotRange) => {
    setIsLoading(true)
    try {
      const res = await FinlyAPI.getNetWorthSnapshots(selectedRange)
      setSnapshots(res.snapshots || [])
    } catch {
      setSnapshots([])
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadSnapshots(range)
  }, [range, loadSnapshots])

  const handleCapture = async () => {
    if (isCapturing) return
    setIsCapturing(true)
    try {
      await FinlyAPI.createNetWorthSnapshot()
      await loadSnapshots(range)
    } catch {
      // Ignore error
    } finally {
      setIsCapturing(false)
    }
  }

  return (
    <Card className="bg-[#18181B] border-white/10">
      <CardHeader className="flex flex-row items-center justify-between gap-3 pb-3">
        <CardTitle className="text-base font-medium text-zinc-100">
          {ts.title}
        </CardTitle>
        <div className="flex items-center gap-2">
          <Tabs value={range} onValueChange={(v) => setRange(v as SnapshotRange)}>
            <TabsList className="h-8 bg-zinc-900 border border-white/10">
              <TabsTrigger value="1M" className="text-xs px-2.5 h-6">{ts.range1m}</TabsTrigger>
              <TabsTrigger value="3M" className="text-xs px-2.5 h-6">{ts.range3m}</TabsTrigger>
              <TabsTrigger value="6M" className="text-xs px-2.5 h-6">{ts.range6m}</TabsTrigger>
              <TabsTrigger value="1Y" className="text-xs px-2.5 h-6">{ts.range1y}</TabsTrigger>
              <TabsTrigger value="ALL" className="text-xs px-2.5 h-6">{ts.rangeAll}</TabsTrigger>
            </TabsList>
          </Tabs>
          <Button
            variant="outline"
            size="sm"
            onClick={handleCapture}
            disabled={isCapturing}
            className="h-8 border-white/10 bg-zinc-900 text-zinc-200 hover:bg-zinc-800"
          >
            {isCapturing ? (
              <RefreshCw className="w-3.5 h-3.5 mr-1.5 animate-spin" />
            ) : (
              <Camera className="w-3.5 h-3.5 mr-1.5" />
            )}
            <span className="text-xs">{isCapturing ? ts.capturing : ts.captureNow}</span>
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="h-[220px] flex items-center justify-center text-xs text-zinc-500">
            <RefreshCw className="w-4 h-4 animate-spin mr-2" />
            {t.common.loading}
          </div>
        ) : snapshots.length === 0 ? (
          <div className="h-[220px] flex flex-col items-center justify-center gap-3 text-center">
            <p className="text-sm text-zinc-400 max-w-md">{ts.empty}</p>
            <Button
              variant="outline"
              size="sm"
              onClick={handleCapture}
              disabled={isCapturing}
              className="border-white/10 bg-zinc-900 text-zinc-100 hover:bg-zinc-800"
            >
              <Camera className="w-3.5 h-3.5 mr-1.5" />
              {ts.captureNow}
            </Button>
          </div>
        ) : (
          <div className="h-[220px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={snapshots} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="finlyNetWorthGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <XAxis
                  dataKey="date"
                  stroke="#71717a"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                />
                <YAxis
                  stroke="#71717a"
                  fontSize={11}
                  tickLine={false}
                  axisLine={false}
                  width={65}
                  tickFormatter={(v) => (isPrivate ? "•••" : `${Math.round(v / 1000)}k€`)}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#09090B",
                    borderColor: "rgba(255,255,255,0.1)",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                  formatter={(value: any) => [formatAmount(Number(value || 0)), ts.netWorth]}
                />
                <Area
                  type="monotone"
                  dataKey="net_worth"
                  stroke="#10b981"
                  strokeWidth={2}
                  fill="url(#finlyNetWorthGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
