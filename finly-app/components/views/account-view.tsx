"use client"

import React, { useState, useEffect, useCallback, useMemo, useRef } from "react"
import Image from "next/image"
import { useRouter, useSearchParams } from "next/navigation"
import {
  Building2,
  CreditCard,
  Wallet,
  PiggyBank,
  Landmark,
  Plus,
  RefreshCw,
  Edit2,
  Trash2,
  Copy,
  Check,
  ShieldCheck,
  User as UserIcon,
  Mail,
  Lock,
  Download,
  HardDrive,
  Database,
  AlertTriangle,
  Globe,
  X,
  LogOut,
  ChevronRight,
  ArrowLeft,
  HelpCircle,
  Camera,
  FolderTree,
  Upload,
  Wand2,
  Activity,
  Bot,
  Cpu,
  Cloud,
  Key,
  Eye,
  EyeOff,
  Sparkles,
  CheckCircle2,
  AlertCircle,
  ArrowUpCircle,
  Terminal,
} from "lucide-react"
import { useAuth } from "@/components/auth-context"
import { usePrivacy } from "@/components/privacy-context"
import { useI18n } from "@/components/i18n-context"
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Progress } from "@/components/ui/progress"
import { AssistantAPI } from "@/lib/api/assistant-api"
import { AIProviderType, AISettingsConfig, AssistantStatus } from "@/lib/types/finance"
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog"
import { BankLogo } from "@/components/ui/bank-icons"
import { WoobModal } from "@/components/modals/woob-modal"
import { CsvImportModal } from "@/components/modals/csv-import-modal"
import { ImportCredentialsModal, PendingBankConnection } from "@/components/modals/import-credentials-modal"
import { SyncFeedbackModal } from "@/components/modals/sync-feedback-modal"
import { AvatarPickerModal } from "@/components/modals/avatar-picker-modal"
import { UpdateModal } from "@/components/update-modal"
import { AdminView } from "@/components/views/admin-view"
import { CategoryManager } from "@/components/categories/category-manager"
import { RuleManager } from "@/components/rules/rule-manager"
import { McpSettings } from "@/components/mcp/mcp-settings"
import { FinlyAPI } from "@/lib/api/finly-api"
import { Account, BankConnection, User, SyncResult, BankSyncError, VersionCheckInfo } from "@/lib/types/finance"
import { getLineFaceAvatarUri } from "@/lib/avatar"
import { cn } from "@/lib/utils"

type AccountTab = "profile" | "categories" | "rules" | "security" | "preferences" | "banks" | "backup" | "mcp" | "admin"

export function AccountView() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { user, logout, updateUser } = useAuth()
  const { formatAmount } = usePrivacy()
  const { t, language, setLanguage } = useI18n()

  const tabParam = searchParams.get("tab") as AccountTab | null

  // Navigation Tab State
  const [activeTab, setActiveTab] = useState<AccountTab>(() => {
    if (tabParam && ["profile", "categories", "rules", "security", "preferences", "banks", "backup", "mcp", "admin"].includes(tabParam)) {
      return tabParam
    }
    return "profile"
  })
  const [mobileSubView, setMobileSubView] = useState<"menu" | AccountTab>(() => {
    if (tabParam && ["profile", "categories", "rules", "security", "preferences", "banks", "backup", "mcp", "admin"].includes(tabParam)) {
      return tabParam
    }
    return "menu"
  })

  // Synchronize when URL search params change
  useEffect(() => {
    if (tabParam && ["profile", "categories", "rules", "security", "preferences", "banks", "backup", "mcp", "admin"].includes(tabParam)) {
      setActiveTab(tabParam)
      setMobileSubView(tabParam)
    }
  }, [tabParam])

  const selectTab = useCallback((tab: AccountTab) => {
    setActiveTab(tab)
    setMobileSubView(tab)
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href)
      url.searchParams.set("tab", tab)
      window.history.replaceState(null, "", url.toString())
    }
  }, [])

  const handleMobileBack = useCallback(() => {
    setMobileSubView("menu")
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href)
      url.searchParams.delete("tab")
      window.history.replaceState(null, "", url.toString())
    }
  }, [])

  // Close handler (X button or Escape key)
  const handleClose = useCallback(() => {
    if (typeof window !== "undefined" && window.history.length > 1) {
      router.back()
    } else {
      router.push("/")
    }
  }, [router])

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        handleClose()
      }
    }
    window.addEventListener("keydown", handleKeyDown)
    return () => window.removeEventListener("keydown", handleKeyDown)
  }, [handleClose])

  // Data States
  const [accounts, setAccounts] = useState<Account[]>([])
  const [bankConnections, setBankConnections] = useState<BankConnection[]>([])
  const [totalBalance, setTotalBalance] = useState<number>(0)
  const [isLoading, setIsLoading] = useState<boolean>(true)
  const [isSyncingAll, setIsSyncingAll] = useState<boolean>(false)
  const [syncFeedback, setSyncFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null)

  // Profile Edit States
  const [firstName, setFirstName] = useState<string>("")
  const [lastName, setLastName] = useState<string>("")
  const [isSavingProfile, setIsSavingProfile] = useState<boolean>(false)
  const [profileSuccessMsg, setProfileSuccessMsg] = useState<string | null>(null)

  useEffect(() => {
    if (user?.full_name) {
      const parts = user.full_name.trim().split(/\s+/)
      setFirstName(parts[0] || "")
      setLastName(parts.slice(1).join(" ") || "")
    } else if (user?.email) {
      setFirstName(user.email.split("@")[0])
      setLastName("")
    }
  }, [user])

  const [isAvatarModalOpen, setIsAvatarModalOpen] = useState<boolean>(false)

  const handleSaveAvatar = async (seed: string | null) => {
    if (!user) return
    const optimisticUser: User = {
      ...user,
      avatar_seed: seed || undefined,
    }
    updateUser(optimisticUser)
    try {
      const persisted = await FinlyAPI.updateProfile({
        avatar_seed: seed || "",
      })
      updateUser(persisted)
    } catch {
      // Offline fallback: keep optimisticUser in local storage
    }
  }

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSavingProfile(true)
    try {
      const updatedFullName = `${firstName} ${lastName}`.trim()
      if (user) {
        const optimisticUser: User = { ...user, full_name: updatedFullName }
        updateUser(optimisticUser)
      }
      const persisted = await FinlyAPI.updateProfile({
        full_name: updatedFullName,
      })
      updateUser(persisted)
      setProfileSuccessMsg(language === "fr" ? "Profil mis à jour avec succès." : "Profile updated successfully.")
      setTimeout(() => setProfileSuccessMsg(null), 3500)
    } catch {
      setProfileSuccessMsg(language === "fr" ? "Profil mis à jour localement." : "Profile updated locally.")
      setTimeout(() => setProfileSuccessMsg(null), 3500)
    } finally {
      setIsSavingProfile(false)
    }
  }

  // Modals & Actions States
  const [isWoobOpen, setIsWoobOpen] = useState<boolean>(false)
  const [isStatementImportOpen, setIsStatementImportOpen] = useState<boolean>(false)
  const [editingAccount, setEditingAccount] = useState<Account | null>(null)
  const [editName, setEditName] = useState<string>("")
  const [editType, setEditType] = useState<string>("")
  const [isSavingAccount, setIsSavingAccount] = useState<boolean>(false)

  // Deletion Confirmation States
  const [accountToDelete, setAccountToDelete] = useState<Account | null>(null)
  const [bankToDelete, setBankToDelete] = useState<string | null>(null)
  const [isDeleting, setIsDeleting] = useState<boolean>(false)

  // Copy Feedback
  const [copiedId, setCopiedId] = useState<string | null>(null)

  const handleCopyEmail = (emailText: string) => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      navigator.clipboard.writeText(emailText)
      setCopiedId("email")
      setTimeout(() => setCopiedId(null), 2000)
    }
  }

  // Password Update States
  const [currentPassword, setCurrentPassword] = useState<string>("")
  const [newPassword, setNewPassword] = useState<string>("")
  const [confirmPassword, setConfirmPassword] = useState<string>("")
  const [pwdErrorMsg, setPwdErrorMsg] = useState<string | null>(null)
  const [pwdSuccessMsg, setPwdSuccessMsg] = useState<string | null>(null)
  const [isUpdatingPwd, setIsUpdatingPwd] = useState<boolean>(false)

  // Backup / Export States
  const [isExportingJSON, setIsExportingJSON] = useState<boolean>(false)
  const [isImportingJSON, setIsImportingJSON] = useState<boolean>(false)
  const [exportSuccessMsg, setExportSuccessMsg] = useState<string | null>(null)
  const [importSuccessMsg, setImportSuccessMsg] = useState<string | null>(null)
  const [importErrorMsg, setImportErrorMsg] = useState<string | null>(null)
  const [importSummary, setImportSummary] = useState<{
    accounts: number
    transactions: number
    projects: number
    budgets: number
  } | null>(null)

  // Sync Settings States
  const [autoSyncEnabled, setAutoSyncEnabled] = useState<boolean>(false)
  const [syncInterval, setSyncInterval] = useState<number>(12)
  const [syncTime, setSyncTime] = useState<string>("08:00")
  const [isSavingSyncSettings, setIsSavingSyncSettings] = useState<boolean>(false)
  const [syncSettingsSuccessMsg, setSyncSettingsSuccessMsg] = useState<string | null>(null)

  const [isCredentialsModalOpen, setIsCredentialsModalOpen] = useState<boolean>(false)
  const [pendingBankConnections, setPendingBankConnections] = useState<PendingBankConnection[]>([])
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  // AI Assistant Multi-Provider State
  const [aiMode, setAiMode] = useState<"disabled" | "local" | "cloud">("disabled")
  const [aiProvider, setAiProvider] = useState<AIProviderType>("ollama")
  const [aiApiKey, setAiApiKey] = useState<string>("")
  const [aiModel, setAiModel] = useState<string>("")
  const [aiBaseUrl, setAiBaseUrl] = useState<string>("")
  const [showApiKey, setShowApiKey] = useState<boolean>(false)
  const [ollamaStatus, setOllamaStatus] = useState<AssistantStatus | null>(null)
  const [isTestingKey, setIsTestingKey] = useState<boolean>(false)
  const [testKeyFeedback, setTestKeyFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null)
  const [isInstallingOllama, setIsInstallingOllama] = useState<boolean>(false)
  const [installOllamaFeedback, setInstallOllamaFeedback] = useState<string | null>(null)
  const [isPullingStarterModel, setIsPullingStarterModel] = useState<boolean>(false)
  const [pullProgress, setPullProgress] = useState<number>(0)
  const [aiSettingsSavedFeedback, setAiSettingsSavedFeedback] = useState<string | null>(null)

  useEffect(() => {
    if (typeof window !== "undefined") {
      const stored = localStorage.getItem("finly_ai_settings")
      if (stored) {
        try {
          const parsed: AISettingsConfig = JSON.parse(stored)
          setAiMode(parsed.mode || (parsed.enabled ? (parsed.provider === "ollama" ? "local" : "cloud") : "disabled"))
          setAiProvider(parsed.provider || "ollama")
          setAiApiKey(parsed.apiKey || "")
          setAiModel(parsed.model || "")
          setAiBaseUrl(parsed.baseUrl || "")
        } catch {}
      } else {
        const legacyEnabled = localStorage.getItem("finly_assistant_enabled") === "true"
        if (legacyEnabled) {
          setAiMode("local")
          setAiProvider("ollama")
        }
      }
    }
  }, [])

  useEffect(() => {
    if (aiMode === "local") {
      AssistantAPI.getStatus()
        .then((res) => {
          if (res?.ollama) setOllamaStatus(res.ollama)
        })
        .catch(() => {})
    }
  }, [aiMode])

  // Application Update Check States (Preferences Tab)
  const [updateInfo, setUpdateInfo] = useState<VersionCheckInfo | null>(null)
  const [isCheckingUpdate, setIsCheckingUpdate] = useState<boolean>(false)
  const [updateCheckStatus, setUpdateCheckStatus] = useState<"idle" | "up_to_date" | "update_available" | "error">("idle")
  const [isUpdateModalOpen, setIsUpdateModalOpen] = useState<boolean>(false)

  const handleCheckUpdate = async () => {
    setIsCheckingUpdate(true)
    setUpdateCheckStatus("idle")
    try {
      const info = await FinlyAPI.checkAppVersion()
      setUpdateInfo(info)
      if (info && info.has_update) {
        setUpdateCheckStatus("update_available")
        setIsUpdateModalOpen(true)
      } else {
        setUpdateCheckStatus("up_to_date")
      }
    } catch {
      setUpdateCheckStatus("error")
    } finally {
      setIsCheckingUpdate(false)
    }
  }

  useEffect(() => {
    if (activeTab === "preferences" && !updateInfo) {
      FinlyAPI.checkAppVersion()
        .then((info) => {
          if (info) {
            setUpdateInfo(info)
            if (info.has_update) {
              setUpdateCheckStatus("update_available")
            }
          }
        })
        .catch(() => {})
    }
  }, [activeTab, updateInfo])

  const handleSaveAISettings = (newMode?: "disabled" | "local" | "cloud", newProvider?: AIProviderType) => {
    const targetMode = newMode !== undefined ? newMode : aiMode
    const targetProvider = newProvider !== undefined ? newProvider : aiProvider
    const isEnabled = targetMode !== "disabled"

    const config: AISettingsConfig = {
      enabled: isEnabled,
      mode: targetMode,
      provider: targetMode === "local" ? "ollama" : (targetProvider === "ollama" ? "openai" : targetProvider),
      apiKey: aiApiKey,
      model: aiModel,
      baseUrl: aiBaseUrl,
    }

    if (typeof window !== "undefined") {
      localStorage.setItem("finly_ai_settings", JSON.stringify(config))
      localStorage.setItem("finly_assistant_enabled", isEnabled ? "true" : "false")
      window.dispatchEvent(new Event("finly_assistant_toggled"))
    }

    setAiSettingsSavedFeedback(t.assistant.settingsSaved)
    setTimeout(() => setAiSettingsSavedFeedback(null), 3500)
  }

  const handleTestApiKey = async () => {
    setIsTestingKey(true)
    setTestKeyFeedback(null)
    try {
      const res = await AssistantAPI.testProvider({
        provider: aiProvider,
        apiKey: aiApiKey,
        model: aiModel,
        baseUrl: aiBaseUrl,
      })
      if (res.success) {
        setTestKeyFeedback({
          type: "success",
          message: res.message || t.assistant.apiKeyValid,
        })
      } else {
        setTestKeyFeedback({
          type: "error",
          message: res.error || t.assistant.apiKeyInvalid,
        })
      }
    } catch (err: any) {
      setTestKeyFeedback({
        type: "error",
        message: err.message || t.assistant.apiKeyInvalid,
      })
    } finally {
      setIsTestingKey(false)
    }
  }

  const handleInstallOllama = async () => {
    setIsInstallingOllama(true)
    setInstallOllamaFeedback(t.assistant.installingOllama)
    try {
      const res = await AssistantAPI.installEngine()
      setInstallOllamaFeedback(res.message || "Lancement de l'installeur...")
      setTimeout(async () => {
        try {
          const st = await AssistantAPI.getStatus()
          if (st?.ollama) setOllamaStatus(st.ollama)
        } catch {}
      }, 5000)
    } catch (err: any) {
      setInstallOllamaFeedback(err.message || "Erreur lors de l'installation")
    } finally {
      setIsInstallingOllama(false)
    }
  }

  const handleDownloadStarterModel = async () => {
    setIsPullingStarterModel(true)
    setPullProgress(0)
    try {
      await AssistantAPI.streamPullModel("qwen2.5:1.5b", (p) => {
        setPullProgress(p.percent)
        if (p.done) {
          setIsPullingStarterModel(false)
          AssistantAPI.getStatus().then((st) => {
            if (st?.ollama) setOllamaStatus(st.ollama)
          })
        }
      })
    } catch {
      setIsPullingStarterModel(false)
    }
  }

  // Load Data
  const loadData = useCallback(async () => {
    setIsLoading(true)
    try {
      const [accRes, connsRes] = await Promise.all([
        FinlyAPI.getAccounts(),
        FinlyAPI.getBankConnections(),
      ])
      setAccounts(accRes.accounts || [])
      setTotalBalance(accRes.total_balance || 0)
      setBankConnections(connsRes || [])
    } catch {
      // Offline fallback
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  // Aggregate KPI Calculations
  const { checkingTotal, savingsTotal } = useMemo(() => {
    let chkSum = 0
    let savSum = 0

    for (const a of accounts) {
      const t = (a.type || "").toLowerCase()
      const n = (a.name || "").toLowerCase()
      const isSav = ["livret", "epargne", "épargne", "ldd", "lep", "pea", "assurance", "titre", "placement", "savings", "investment"].some(
        (k) => t.includes(k) || n.includes(k)
      )

      if (isSav) {
        savSum += a.balance
      } else {
        chkSum += a.balance
      }
    }

    return {
      checkingTotal: chkSum,
      savingsTotal: savSum,
    }
  }, [accounts])

  // Group accounts by bank
  const bankGroups = useMemo(() => {
    const map = new Map<string, { bankName: string; accounts: Account[]; totalBalance: number; connection?: BankConnection }>()

    for (const a of accounts) {
      const bName = a.bank || "Banque"
      const existing = map.get(bName) || {
        bankName: bName,
        accounts: [],
        totalBalance: 0,
        connection: bankConnections.find((c) => c.bank_name.toLowerCase() === bName.toLowerCase()),
      }
      existing.accounts.push(a)
      existing.totalBalance += a.balance
      map.set(bName, existing)
    }

    return Array.from(map.values()).sort((a, b) => b.totalBalance - a.totalBalance)
  }, [accounts, bankConnections])

  // Sync Result Modal States
  const [syncResultModalData, setSyncResultModalData] = useState<SyncResult | null>(null)
  const [isSyncResultModalOpen, setIsSyncResultModalOpen] = useState<boolean>(false)

  // Global Sync Action
  const handleSyncAll = async () => {
    setIsSyncingAll(true)
    setSyncFeedback(null)
    try {
      const res = await FinlyAPI.triggerSync()
      await loadData()

      const hasErrors = (res.errors && res.errors.length > 0) || res.status === "error"
      if (hasErrors) {
        setSyncResultModalData(res)
        setIsSyncResultModalOpen(true)
      } else {
        setSyncFeedback({
          type: "success",
          message: res.message || t.syncFeedback.syncSuccessTitle,
        })
      }
    } catch (err: any) {
      setSyncFeedback({
        type: "error",
        message: err.message || (language === "fr" ? "Échec de la synchronisation bancaire." : "Failed to synchronize connected banks."),
      })
    } finally {
      setIsSyncingAll(false)
      setTimeout(() => setSyncFeedback(null), 6000)
    }
  }

  const handleFixSyncError = (err: BankSyncError) => {
    setPendingBankConnections([
      {
        id: err.connection_id,
        backend_name: err.backend_name,
        module_name: err.module_name,
        bank_name: err.bank_name,
        login: err.login || "",
      },
    ])
    setIsCredentialsModalOpen(true)
  }

  const [testingConnId, setTestingConnId] = useState<string | null>(null)

  const handleTestConnection = async (connId: string) => {
    setTestingConnId(connId)
    try {
      const res = await FinlyAPI.testBankConnection(connId)
      setSyncFeedback({
        type: res.status === "connected" ? "success" : "error",
        message: res.bank_name ? `${res.bank_name} : ${res.message}` : res.message,
      })
      await loadData()
    } catch (err: any) {
      setSyncFeedback({
        type: "error",
        message: err.message || (language === "fr" ? "Erreur lors du test de connexion." : "Connection test failed."),
      })
    } finally {
      setTestingConnId(null)
      setTimeout(() => setSyncFeedback(null), 6000)
    }
  }

  // Edit Account
  const handleOpenEditAccount = (account: Account) => {
    setEditingAccount(account)
    setEditName(account.name || "")
    setEditType(account.type || "")
  }

  const handleSaveAccount = async () => {
    if (!editingAccount) return
    setIsSavingAccount(true)
    try {
      await FinlyAPI.updateAccount(editingAccount.id, {
        name: editName,
        account_type: editType,
      })
      await loadData()
      setEditingAccount(null)
    } catch (err: any) {
      alert(err.message || (language === "fr" ? "Erreur lors de la mise à jour du compte." : "Error updating account."))
    } finally {
      setIsSavingAccount(false)
    }
  }

  // Delete Account
  const handleConfirmDeleteAccount = async () => {
    if (!accountToDelete) return
    setIsDeleting(true)
    try {
      await FinlyAPI.deleteAccount(accountToDelete.id)
      await loadData()
      setAccountToDelete(null)
    } catch (err: any) {
      alert(err.message || (language === "fr" ? "Erreur lors de la suppression du compte." : "Error deleting account."))
    } finally {
      setIsDeleting(false)
    }
  }

  // Disconnect Bank
  const handleConfirmDeleteBank = async () => {
    if (!bankToDelete) return
    setIsDeleting(true)
    try {
      await FinlyAPI.deleteBank(bankToDelete)
      await loadData()
      setBankToDelete(null)
    } catch (err: any) {
      alert(err.message || (language === "fr" ? "Erreur lors de la déconnexion de l'établissement." : "Error disconnecting bank."))
    } finally {
      setIsDeleting(false)
    }
  }

  // Copy IBAN
  const handleCopyIban = (iban: string, id: string) => {
    navigator.clipboard.writeText(iban)
    setCopiedId(id)
    setTimeout(() => setCopiedId(null), 2500)
  }

  // Change Password
  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault()
    setPwdErrorMsg(null)
    setPwdSuccessMsg(null)

    if (newPassword.length < 6) {
      setPwdErrorMsg(language === "fr" ? "Le nouveau mot de passe doit contenir au moins 6 caractères." : "New password must be at least 6 characters.")
      return
    }

    if (newPassword !== confirmPassword) {
      setPwdErrorMsg(t.accounts.passwordMismatch)
      return
    }

    setIsUpdatingPwd(true)
    try {
      await FinlyAPI.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      })
      setPwdSuccessMsg(t.accounts.passwordModifiedSuccess)
      setCurrentPassword("")
      setNewPassword("")
      setConfirmPassword("")
    } catch (err: any) {
      setPwdErrorMsg(err.message || (language === "fr" ? "Erreur lors de la modification du mot de passe." : "Error modifying password."))
    } finally {
      setIsUpdatingPwd(false)
    }
  }

  // Populate user sync preferences
  useEffect(() => {
    if (user) {
      if (user.auto_sync_enabled !== undefined) setAutoSyncEnabled(Boolean(user.auto_sync_enabled))
      if (user.sync_interval_hours) setSyncInterval(user.sync_interval_hours)
      if (user.sync_time) setSyncTime(user.sync_time)
    }
  }, [user])

  // Save Auto-Sync Settings
  const handleSaveSyncSettings = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSavingSyncSettings(true)
    setSyncSettingsSuccessMsg(null)
    try {
      await FinlyAPI.updateSyncSettings({
        auto_sync_enabled: autoSyncEnabled,
        sync_interval_hours: Number(syncInterval),
        sync_time: syncTime,
      })
      setSyncSettingsSuccessMsg(t.accounts.preferencesSavedSuccess)
      setTimeout(() => setSyncSettingsSuccessMsg(null), 3500)
    } catch {
      // Error handling
    } finally {
      setIsSavingSyncSettings(false)
    }
  }

  // Export JSON Backup
  const handleExportJSON = async () => {
    setIsExportingJSON(true)
    setExportSuccessMsg(null)
    try {
      const data = await FinlyAPI.exportJsonBackup()
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" })
      const url = URL.createObjectURL(blob)
      const a = document.createElement("a")
      const dateStr = new Date().toISOString().split("T")[0]
      a.href = url
      a.download = `finly_backup_${dateStr}.json`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)

      setExportSuccessMsg(language === "fr" ? "Fichier de sauvegarde exporté avec succès." : "Backup file exported successfully.")
      setTimeout(() => setExportSuccessMsg(null), 4000)
    } catch (err: any) {
      alert(err.message || (language === "fr" ? "Erreur lors de l'exportation." : "Error exporting backup."))
    } finally {
      setIsExportingJSON(false)
    }
  }

  // Import JSON Backup
  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return

    setIsImportingJSON(true)
    setImportErrorMsg(null)
    setImportSuccessMsg(null)
    setImportSummary(null)
    setExportSuccessMsg(null)

    const reader = new FileReader()
    reader.onload = async (event) => {
      try {
        const content = event.target?.result as string
        const parsed = JSON.parse(content)

        if (!parsed || (!parsed.accounts && !parsed.transactions && !parsed.categories && !parsed.projects)) {
          throw new Error(language === "fr" ? "Format de sauvegarde JSON non reconnu ou données manquantes." : "Unrecognized JSON backup format or missing data.")
        }

        const res = await FinlyAPI.importJsonBackup(parsed)
        setImportSummary(res.imported)
        setImportSuccessMsg(t.accounts.restoreSuccess)
        await loadData()

        if (res.pending_connections && res.pending_connections.length > 0) {
          setPendingBankConnections(res.pending_connections)
          setIsCredentialsModalOpen(true)
        }

        setTimeout(() => setImportSuccessMsg(null), 8000)
      } catch (err: any) {
        setImportErrorMsg(err.message || (language === "fr" ? "Fichier JSON invalide ou corrompu." : "Invalid or corrupt JSON file."))
      } finally {
        setIsImportingJSON(false)
        if (fileInputRef.current) {
          fileInputRef.current.value = ""
        }
      }
    }
    reader.onerror = () => {
      setImportErrorMsg(language === "fr" ? "Erreur lors de la lecture du fichier." : "Error reading file.")
      setIsImportingJSON(false)
    }
    reader.readAsText(file)
  }

  // User initials
  const initials = user?.full_name
    ? user.full_name
        .split(" ")
        .map((n) => n[0])
        .join("")
        .toUpperCase()
        .slice(0, 2)
    : "U"

  const memberSinceText = useMemo(() => {
    if (user?.created_at) {
      try {
        const date = new Date(user.created_at)
        if (!isNaN(date.getTime())) {
          const monthYear = date.toLocaleDateString(language === "fr" ? "fr-FR" : "en-US", {
            month: "long",
            year: "numeric",
          })
          return t.accounts.memberSince.replace("{date}", monthYear)
        }
      } catch {
        // fallback
      }
    }
    return t.accounts.memberSince.replace("{date}", "2024")
  }, [user, language, t.accounts.memberSince])

  // Mobile Finary Menu (docs/finary/mobile/setting.png)
  const renderMobileMenu = () => (
    <div className="flex flex-col w-full pb-16">
      {/* Top Bar with Back Arrow and Help Button */}
      <div className="flex items-center justify-between pb-6">
        <button
          type="button"
          onClick={handleClose}
          className="w-10 h-10 -ml-2 rounded-full flex items-center justify-center text-zinc-300 hover:text-white transition-colors cursor-pointer"
          aria-label="Retour"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>

        <button
          type="button"
          className="px-3.5 py-1.5 rounded-full bg-[#fde68a]/15 border border-[#fde68a]/30 text-[#fde68a] text-xs font-semibold flex items-center gap-1.5 cursor-pointer hover:bg-[#fde68a]/25 transition-colors"
        >
          <span>{t.accounts.needHelp}</span>
          <HelpCircle className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Profile Hero Block (Avatar + Name + Member Since) */}
      <div className="flex items-center gap-4 pt-2">
        <div className="relative shrink-0">
          <Avatar className="h-16 w-16 ring-2 ring-indigo-500/30 border border-indigo-400/20 shadow-lg">
            {user?.avatar_seed ? (
              <AvatarImage
                src={getLineFaceAvatarUri(user.avatar_seed)}
                alt={user.full_name || "Avatar"}
              />
            ) : null}
            <AvatarFallback className="bg-gradient-to-br from-indigo-500 to-indigo-700 text-white text-xl font-bold">
              {initials}
            </AvatarFallback>
          </Avatar>
        </div>
        <div className="flex flex-col justify-center min-w-0">
          <span className="text-xl font-bold text-white tracking-tight leading-tight truncate">
            {user?.full_name || (language === "fr" ? "Utilisateur" : "User")}
          </span>
          <span className="text-xs text-zinc-400 mt-1">
            {memberSinceText}
          </span>
        </div>
      </div>

      {/* Finary-style Referral Card */}
      <div className="relative overflow-hidden p-5 rounded-2xl bg-gradient-to-r from-zinc-900 to-zinc-850 border border-white/10 mt-6 mb-7 flex flex-col gap-3 shadow-xl">
        <div className="max-w-[75%]">
          <span className="text-sm font-semibold text-white block leading-snug">
            {language === "fr"
              ? "Invitez vos proches, gérez vos finances en toute sérénité"
              : "Invite your peers, manage your finances with serenity"}
          </span>
        </div>
        <button
          type="button"
          onClick={() => handleCopyEmail(typeof window !== "undefined" ? window.location.origin : "")}
          className="px-4 py-2 rounded-full bg-[#fde68a] hover:bg-[#fcd34d] text-zinc-950 font-bold text-xs w-fit cursor-pointer transition-colors shadow-sm"
        >
          {language === "fr" ? "En savoir plus" : "Learn more"}
        </button>
      </div>

      {/* Section Title: Mon Finly */}
      <h2 className="text-2xl font-extrabold text-white tracking-tight mb-2">
        {t.accounts.myFinly}
      </h2>

      {/* Settings Navigation List (iOS / Finary style) */}
      <div className="flex flex-col divide-y divide-white/5">
        <button
          type="button"
          onClick={() => selectTab("profile")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <UserIcon className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.accounts.profileNav}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        <button
          type="button"
          onClick={() => selectTab("banks")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <RefreshCw className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.accounts.banksNav}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        <button
          type="button"
          onClick={() => selectTab("categories")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <FolderTree className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.accounts.categoriesNav}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        <button
          type="button"
          onClick={() => selectTab("rules")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <Wand2 className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.rules.nav || t.rules.title || (language === "fr" ? "Règles automatiques" : "Automatic Rules")}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        <button
          type="button"
          onClick={() => selectTab("security")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <Lock className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.accounts.securityNav}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        <button
          type="button"
          onClick={() => selectTab("preferences")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <Globe className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.accounts.preferencesNav}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        <button
          type="button"
          onClick={() => selectTab("backup")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <Database className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.accounts.backupNav}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        <button
          type="button"
          onClick={() => selectTab("mcp")}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <Terminal className="w-5 h-5 text-zinc-400" />
            <span className="text-base font-medium text-white">{t.accounts.mcpNav}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </button>

        {user?.role === "admin" && (
          <button
            type="button"
            onClick={() => selectTab("admin")}
            className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
          >
            <div className="flex items-center gap-3.5">
              <ShieldCheck className="w-5 h-5 text-amber-400" />
              <span className="text-base font-medium text-amber-400">{t.nav.admin || "Administration"}</span>
            </div>
            <ChevronRight className="w-5 h-5 text-amber-400/40" />
          </button>
        )}

        <button
          type="button"
          onClick={logout}
          className="flex items-center justify-between py-4 text-left cursor-pointer group active:opacity-75 transition-opacity"
        >
          <div className="flex items-center gap-3.5">
            <LogOut className="w-5 h-5 text-rose-400" />
            <span className="text-base font-medium text-rose-400">{t.auth.logout}</span>
          </div>
          <ChevronRight className="w-5 h-5 text-rose-400/40" />
        </button>

        {/* Version Information */}
        <div className="pt-4 text-center">
          <span className="text-[11px] font-mono text-zinc-500">
            Finly v{process.env.NEXT_PUBLIC_APP_VERSION || "1.0.0"}
          </span>
        </div>
      </div>
    </div>
  )

  // Mobile Finary Profile Details (docs/finary/mobile/setting_setting.png)
  const renderMobileProfile = () => (
    <div className="flex flex-col w-full pb-16">
      {/* Top Bar with Back Arrow and Centered Title */}
      <div className="flex items-center justify-between pb-6">
        <button
          type="button"
          onClick={handleMobileBack}
          className="w-10 h-10 -ml-2 rounded-full flex items-center justify-center text-zinc-300 hover:text-white transition-colors cursor-pointer"
          aria-label="Retour"
        >
          <ArrowLeft className="w-6 h-6" />
        </button>

        <h1 className="text-base font-bold text-white text-center">
          {t.accounts.profileNav}
        </h1>

        <div className="w-10" />
      </div>

      {/* Profile Avatar with Camera change badge */}
      <div className="flex flex-col items-center justify-center pb-3 pt-1">
        <div
          onClick={() => setIsAvatarModalOpen(true)}
          className="relative group cursor-pointer"
          title={t.accounts.changeAvatar}
        >
          <Avatar className="h-20 w-20 ring-2 ring-indigo-500/30 border border-indigo-400/20 shadow-xl transition-transform active:scale-95">
            {user?.avatar_seed ? (
              <AvatarImage
                src={getLineFaceAvatarUri(user.avatar_seed)}
                alt={user.full_name || "Avatar"}
              />
            ) : null}
            <AvatarFallback className="bg-gradient-to-br from-indigo-500 to-indigo-700 text-white text-2xl font-bold">
              {initials}
            </AvatarFallback>
          </Avatar>
          <div className="absolute -bottom-1 -right-1 w-6 h-6 rounded-full bg-indigo-600 border-2 border-[#09090B] flex items-center justify-center text-white shadow-md">
            <Camera className="w-3.5 h-3.5" />
          </div>
        </div>
      </div>

      {/* Form Fields corresponding directly to setting_setting.png */}
      <form onSubmit={handleSaveProfile} className="flex flex-col gap-6 pt-2">
        {profileSuccessMsg && (
          <div className="p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
            <Check className="w-4 h-4 shrink-0" />
            <span>{profileSuccessMsg}</span>
          </div>
        )}

        {/* Prénom */}
        <div className="flex flex-col gap-1 border-b border-white/10 pb-3">
          <label className="text-xs text-zinc-500 font-medium">
            {t.accounts.firstName}
          </label>
          <input
            type="text"
            value={firstName}
            onChange={(e) => setFirstName(e.target.value)}
            placeholder={t.accounts.firstName}
            className="bg-transparent text-white font-semibold text-base outline-none w-full placeholder:text-zinc-600"
          />
        </div>

        {/* Nom */}
        <div className="flex flex-col gap-1 border-b border-white/10 pb-3">
          <label className="text-xs text-zinc-500 font-medium">
            {t.accounts.lastName}
          </label>
          <input
            type="text"
            value={lastName}
            onChange={(e) => setLastName(e.target.value)}
            placeholder={t.accounts.lastName}
            className="bg-transparent text-white font-semibold text-base outline-none w-full placeholder:text-zinc-600"
          />
        </div>

        {/* Email */}
        <div className="flex flex-col gap-1.5 border-b border-white/10 pb-3">
          <label className="text-xs text-zinc-500 font-medium">
            {t.accounts.email}
          </label>
          <div className="flex items-center justify-between gap-2">
            <span className="text-base text-zinc-300 font-medium truncate">{user?.email}</span>
            <button
              type="button"
              onClick={() => handleCopyEmail(user?.email || "")}
              className="p-2 rounded-xl bg-white/5 hover:bg-white/10 text-zinc-400 hover:text-white transition-colors cursor-pointer shrink-0"
              title="Copier l'email"
            >
              {copiedId === "email" ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4 text-zinc-400" />}
            </button>
          </div>
          <div className="flex items-center gap-1.5 text-xs text-emerald-400 bg-emerald-500/10 border border-emerald-500/20 px-2.5 py-0.5 rounded-md w-fit mt-1">
            <Check className="w-3.5 h-3.5" />
            <span>{t.accounts.verifiedBadge}</span>
          </div>
        </div>

        {/* Langue */}
        <button
          type="button"
          onClick={() => setLanguage(language === "fr" ? "en" : "fr")}
          className="flex items-center justify-between py-3.5 border-b border-white/10 w-full text-left cursor-pointer group"
        >
          <div className="flex flex-col gap-0.5">
            <span className="text-xs text-zinc-500 font-medium">
              {language === "fr" ? "Langue" : "Language"}
            </span>
            <span className="text-base text-white font-semibold">
              {language === "fr" ? "Français" : "English"}
            </span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500 group-hover:text-zinc-300 transition-colors" />
        </button>

        {/* Devise */}
        <div className="flex items-center justify-between py-3.5 border-b border-white/10 w-full">
          <div className="flex flex-col gap-0.5">
            <span className="text-xs text-zinc-500 font-medium">
              {t.accounts.currency}
            </span>
            <span className="text-base text-white font-semibold">€ - EUR</span>
          </div>
          <ChevronRight className="w-5 h-5 text-zinc-500" />
        </div>

        {/* Supprimer mon compte */}
        <div className="flex flex-col gap-1 pt-4">
          <span className="text-base font-bold text-white">
            {t.accounts.deleteAccountTitle}
          </span>
          <p className="text-xs text-zinc-400 leading-relaxed">
            {t.accounts.deleteAccountDesc}
          </p>
        </div>

        {/* Valider Button */}
        <div className="pt-6">
          <Button
            type="submit"
            disabled={isSavingProfile}
            className="w-full py-3.5 h-12 rounded-2xl bg-[#27272A] hover:bg-[#3F3F46] text-white font-semibold text-sm transition-all cursor-pointer shadow-lg active:scale-[0.99]"
          >
            {isSavingProfile
              ? (language === "fr" ? "Enregistrement..." : "Saving...")
              : t.accounts.validateBtn}
          </Button>
        </div>
      </form>
    </div>
  )

  return (
    <div className="fixed inset-0 z-[100] bg-[#09090B] overflow-y-auto min-h-screen text-white">
      <div className="max-w-6xl mx-auto px-5 py-6 sm:px-10 sm:py-8 flex flex-col min-h-full">
        {/* MOBILE LAYOUT (Directly matching Finary setting.png & setting_setting.png) */}
        <div className="block md:hidden w-full">
          {mobileSubView === "menu" && renderMobileMenu()}
          {mobileSubView === "profile" && renderMobileProfile()}
          {mobileSubView !== "menu" && mobileSubView !== "profile" && (
            <div className="flex items-center justify-between pb-4 border-b border-white/5 mb-6">
              <button
                type="button"
                onClick={handleMobileBack}
                className="w-10 h-10 -ml-2 rounded-full flex items-center justify-center text-zinc-300 hover:text-white transition-colors cursor-pointer"
                aria-label="Retour"
              >
                <ArrowLeft className="w-6 h-6" />
              </button>
              <h1 className="text-base font-bold text-white text-center">
                {mobileSubView === "categories" && t.accounts.categoriesNav}
                {mobileSubView === "rules" && (t.rules.nav || t.rules.title || (language === "fr" ? "Règles automatiques" : "Automatic Rules"))}
                {mobileSubView === "banks" && t.accounts.banksNav}
                {mobileSubView === "security" && t.accounts.securityNav}
                {mobileSubView === "preferences" && t.accounts.preferencesNav}
                {mobileSubView === "backup" && t.accounts.backupNav}
                {mobileSubView === "mcp" && t.accounts.mcpNav}
                {mobileSubView === "admin" && (t.nav.admin || "Administration")}
              </h1>
              <div className="w-10" />
            </div>
          )}
        </div>

        {/* DESKTOP Top Header Bar */}
        <header className="hidden md:flex w-full items-center justify-between pb-8">
          <div className="flex items-center gap-2">
            <Image
              src="/logo-full.png"
              alt="Finly"
              width={140}
              height={39}
              className="h-7 sm:h-8 w-auto object-contain"
              priority
            />
          </div>

          <button
            type="button"
            onClick={handleClose}
            aria-label="Fermer"
            className="w-10 h-10 rounded-full bg-zinc-900 border border-white/10 hover:border-white/20 hover:bg-zinc-800 flex items-center justify-center text-zinc-400 hover:text-white transition-all cursor-pointer shadow-lg"
          >
            <X className="w-5 h-5" />
          </button>
        </header>

        {/* DESKTOP Page Title */}
        <div className="hidden md:block mb-8">
          <h1 className="text-2xl sm:text-3xl font-bold text-white tracking-tight">
            {t.accounts.manageAccount || "Gérer mon compte"}
          </h1>
        </div>

        {/* Content Layout: Responsive between mobile subviews and desktop two-column */}
        <div className={cn(
          "w-full flex-1 pb-16",
          mobileSubView === "menu" || mobileSubView === "profile"
            ? "hidden md:flex md:flex-row items-start gap-8 lg:gap-12"
            : "flex flex-col md:flex-row items-start gap-8 lg:gap-12"
        )}>
          {/* Left Navigation Sidebar (Desktop only) */}
          <aside className="hidden md:flex w-full md:w-64 lg:w-72 shrink-0 flex-col gap-6">
            {/* Group 1: Gérer mon compte */}
            <div className="flex flex-col gap-1">
              <div className="text-[11px] font-semibold text-zinc-500 uppercase tracking-wider px-3 mb-1.5">
                {t.accounts.groupAccount || "Gérer mon compte"}
              </div>
              <button
                type="button"
                onClick={() => selectTab("profile")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "profile"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <UserIcon className="w-4 h-4 text-zinc-400" />
                <span>{t.accounts.profileNav || "Mon profil"}</span>
              </button>

              <button
                type="button"
                onClick={() => selectTab("security")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "security"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <Lock className="w-4 h-4 text-zinc-400" />
                <span>{t.accounts.securityNav || "Sécurité"}</span>
              </button>

              <button
                type="button"
                onClick={() => selectTab("preferences")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "preferences"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <Globe className="w-4 h-4 text-zinc-400" />
                <span>{t.accounts.preferencesNav || "Préférences"}</span>
              </button>
            </div>

            {/* Group 2: Comptes & Banques */}
            <div className="flex flex-col gap-1">
              <div className="text-[11px] font-semibold text-zinc-500 uppercase tracking-wider px-3 mb-1.5">
                {t.accounts.groupBanks || "Comptes & Banques"}
              </div>
              <button
                type="button"
                onClick={() => selectTab("banks")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "banks"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <Building2 className="w-4 h-4 text-zinc-400" />
                <span>{t.accounts.banksNav || "Comptes synchronisés"}</span>
              </button>

              <button
                type="button"
                onClick={() => selectTab("categories")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "categories"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <FolderTree className="w-4 h-4 text-zinc-400" />
                <span>{t.accounts.categoriesNav || "Catégories"}</span>
              </button>

              <button
                type="button"
                onClick={() => selectTab("rules")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "rules"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <Wand2 className="w-4 h-4 text-zinc-400" />
                <span>{t.rules.nav || t.rules.title || (language === "fr" ? "Règles automatiques" : "Automatic Rules")}</span>
              </button>
            </div>

            {/* Group 3: Sauvegarde & Données */}
            <div className="flex flex-col gap-1">
              <div className="text-[11px] font-semibold text-zinc-500 uppercase tracking-wider px-3 mb-1.5">
                {t.accounts.groupData || "Données & Sécurité"}
              </div>
              <button
                type="button"
                onClick={() => selectTab("backup")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "backup"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <Database className="w-4 h-4 text-zinc-400" />
                <span>{t.accounts.backupNav || "Sauvegarde & Données"}</span>
              </button>

              <button
                type="button"
                onClick={() => selectTab("mcp")}
                className={cn(
                  "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                  activeTab === "mcp"
                    ? "bg-zinc-800 text-white font-semibold shadow-sm"
                    : "text-zinc-400 hover:text-white hover:bg-zinc-900/60"
                )}
              >
                <Terminal className="w-4 h-4 text-zinc-400" />
                <span>{t.accounts.mcpNav || "MCP Server"}</span>
              </button>
            </div>

            {/* Group 4: Administration */}
            {user?.role === "admin" && (
              <div className="flex flex-col gap-1">
                <div className="text-[11px] font-semibold text-amber-500/80 uppercase tracking-wider px-3 mb-1.5">
                  {t.nav.admin || "Administration"}
                </div>
                <button
                  type="button"
                  onClick={() => selectTab("admin")}
                  className={cn(
                    "flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all text-left cursor-pointer",
                    activeTab === "admin"
                      ? "bg-amber-500/15 border border-amber-500/30 text-amber-300 font-semibold shadow-sm"
                      : "text-amber-400/70 hover:text-amber-300 hover:bg-amber-500/10"
                  )}
                >
                  <ShieldCheck className="w-4 h-4 text-amber-400" />
                  <span>{t.nav.admin || "Administration"}</span>
                </button>
              </div>
            )}

            {/* Logout Button */}
            <div className="pt-4 border-t border-white/5 space-y-3">
              <button
                type="button"
                onClick={logout}
                className="flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium text-rose-400 hover:text-rose-300 hover:bg-rose-500/10 transition-colors w-full text-left cursor-pointer"
              >
                <LogOut className="w-4 h-4" />
                <span>{t.auth.logout || "Se déconnecter"}</span>
              </button>

              <div className="px-3 text-[11px] font-mono text-zinc-500">
                Finly v{process.env.NEXT_PUBLIC_APP_VERSION || "1.0.0"}
              </div>
            </div>
          </aside>

          {/* Right Content Panel */}
          <main className="flex-1 min-w-0 w-full">
            {/* TAB 1: MON PROFIL */}
            {activeTab === "profile" && (
              <div className="flex flex-col gap-6 max-w-2xl">
                <Card className="p-6 sm:p-8 border-white/10 bg-[#18181B] rounded-3xl shadow-xl">
                  <div className="flex flex-col gap-6">
                    {/* Header with Avatar and User Information */}
                    <div className="flex items-center gap-5 pb-6 border-b border-white/5">
                      <div
                        onClick={() => setIsAvatarModalOpen(true)}
                        className="relative group cursor-pointer shrink-0"
                        title={t.accounts.changeAvatar}
                      >
                        <Avatar className="h-16 w-16 ring-2 ring-indigo-500/30 border border-indigo-400/20 shadow-lg transition-transform group-hover:scale-105">
                          {user?.avatar_seed ? (
                            <AvatarImage
                              src={getLineFaceAvatarUri(user.avatar_seed)}
                              alt={user.full_name || "Avatar"}
                            />
                          ) : null}
                          <AvatarFallback className="bg-indigo-600 text-white font-bold text-xl">
                            {initials}
                          </AvatarFallback>
                        </Avatar>
                        <div className="absolute inset-0 rounded-full bg-black/40 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                          <Camera className="w-5 h-5 text-white" />
                        </div>
                        <div className="absolute -bottom-1 -right-1 w-5 h-5 rounded-full bg-indigo-600 border border-[#09090B] flex items-center justify-center text-white shadow-sm">
                          <Camera className="w-3 h-3" />
                        </div>
                      </div>
                      <div className="flex flex-col gap-1">
                        <div className="flex items-center gap-2.5 flex-wrap">
                          <span className="text-lg font-bold text-white">
                            {user?.full_name || (language === "fr" ? "Utilisateur" : "User")}
                          </span>
                          <Badge variant="outline" className="border-emerald-500/30 bg-emerald-500/10 text-emerald-400 text-[10px] py-0.5 px-2">
                            {t.accounts.verifiedBadge || "VÉRIFIÉ"}
                          </Badge>
                        </div>
                        <div className="flex items-center gap-2.5 flex-wrap mt-0.5">
                          <span className="text-xs text-zinc-400">{user?.email}</span>
                        </div>
                      </div>
                    </div>

                    {/* Form Fields: Prénom, Nom, Email */}
                    <form onSubmit={handleSaveProfile} className="flex flex-col gap-5">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div className="flex flex-col gap-1.5">
                          <label className="text-xs font-semibold text-zinc-400">
                            {t.accounts.firstName || "Prénom"}
                          </label>
                          <Input
                            type="text"
                            value={firstName}
                            onChange={(e) => setFirstName(e.target.value)}
                            className="bg-zinc-900 border-white/10 text-white rounded-xl text-xs h-10 focus:border-indigo-500"
                          />
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <label className="text-xs font-semibold text-zinc-400">
                            {t.accounts.lastName || "Nom"}
                          </label>
                          <Input
                            type="text"
                            value={lastName}
                            onChange={(e) => setLastName(e.target.value)}
                            className="bg-zinc-900 border-white/10 text-white rounded-xl text-xs h-10 focus:border-indigo-500"
                          />
                        </div>

                        <div className="flex flex-col gap-1.5 sm:col-span-2">
                          <div className="flex items-center justify-between">
                            <label className="text-xs font-semibold text-zinc-400">
                              {t.accounts.email || "Adresse email"}
                            </label>
                            <span className="text-[10px] font-semibold text-emerald-400 flex items-center gap-1">
                              <Check className="w-3 h-3" />
                              {t.accounts.verifiedBadge || "Vérifié"}
                            </span>
                          </div>
                          <Input
                            type="email"
                            value={user?.email || ""}
                            disabled
                            className="bg-zinc-900/60 border-white/5 text-zinc-300 rounded-xl text-xs h-10 cursor-not-allowed opacity-80"
                          />
                        </div>
                      </div>

                      {profileSuccessMsg && (
                        <div className="p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
                          <Check className="w-4 h-4 shrink-0" />
                          <span>{profileSuccessMsg}</span>
                        </div>
                      )}

                      <div className="flex justify-end pt-2">
                        <Button
                          type="submit"
                          disabled={isSavingProfile}
                          className="bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs h-10 px-5 font-semibold shadow-md shadow-indigo-600/20 cursor-pointer"
                        >
                          {isSavingProfile ? t.common.loading : (language === "fr" ? "Enregistrer les modifications" : "Save changes")}
                        </Button>
                      </div>
                    </form>
                  </div>
                </Card>
              </div>
            )}

            {/* TAB: CATÉGORIES */}
            {activeTab === "categories" && (
              <div className="flex flex-col gap-6 w-full">
                <CategoryManager onCategoryChanged={loadData} />
              </div>
            )}

            {/* TAB: RÈGLES AUTOMATIQUES */}
            {activeTab === "rules" && (
              <div className="flex flex-col gap-6 w-full">
                <RuleManager onRulesChanged={loadData} />
              </div>
            )}

            {/* TAB 2: SÉCURITÉ */}
            {activeTab === "security" && (
              <div className="flex flex-col gap-6 max-w-2xl">
                <Card className="p-6 sm:p-8 border-white/10 bg-[#18181B] rounded-3xl shadow-xl">
                  <CardHeader className="p-0 pb-5">
                    <CardTitle className="text-base font-bold text-white">
                      {t.accounts.changePasswordTitle}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="p-0">
                    <form onSubmit={handleChangePassword} className="flex flex-col gap-4">
                      {pwdErrorMsg && (
                        <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
                          {pwdErrorMsg}
                        </div>
                      )}
                      {pwdSuccessMsg && (
                        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
                          <Check className="w-4 h-4 shrink-0" />
                          <span>{pwdSuccessMsg}</span>
                        </div>
                      )}

                      <div className="flex flex-col gap-1.5">
                        <label className="text-xs font-semibold text-zinc-400">{t.accounts.currentPassword}</label>
                        <Input
                          type="password"
                          placeholder="••••••••"
                          value={currentPassword}
                          onChange={(e) => setCurrentPassword(e.target.value)}
                          required
                          className="bg-zinc-900 border-white/10 text-white rounded-xl text-xs h-10 focus:border-indigo-500"
                        />
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                        <div className="flex flex-col gap-1.5">
                          <label className="text-xs font-semibold text-zinc-400">{t.accounts.newPassword}</label>
                          <Input
                            type="password"
                            placeholder={language === "fr" ? "Au moins 6 caractères" : "At least 6 characters"}
                            value={newPassword}
                            onChange={(e) => setNewPassword(e.target.value)}
                            required
                            className="bg-zinc-900 border-white/10 text-white rounded-xl text-xs h-10 focus:border-indigo-500"
                          />
                        </div>

                        <div className="flex flex-col gap-1.5">
                          <label className="text-xs font-semibold text-zinc-400">{t.accounts.confirmPassword}</label>
                          <Input
                            type="password"
                            placeholder={language === "fr" ? "Répéter le mot de passe" : "Repeat new password"}
                            value={confirmPassword}
                            onChange={(e) => setConfirmPassword(e.target.value)}
                            required
                            className="bg-zinc-900 border-white/10 text-white rounded-xl text-xs h-10 focus:border-indigo-500"
                          />
                        </div>
                      </div>

                      <div className="flex justify-end mt-2">
                        <Button
                          type="submit"
                          disabled={isUpdatingPwd}
                          className="bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs h-10 px-5 font-semibold shadow-md shadow-indigo-600/20 cursor-pointer"
                        >
                          {isUpdatingPwd ? t.common.loading : t.accounts.savePassword}
                        </Button>
                      </div>
                    </form>
                  </CardContent>
                </Card>

                {/* Security Guarantee Box */}
                <Card className="p-5 border-white/10 bg-zinc-900/40 rounded-2xl flex items-center gap-4">
                  <div className="w-10 h-10 rounded-xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400 shrink-0">
                    <ShieldCheck className="w-5 h-5" />
                  </div>
                  <div className="flex flex-col">
                    <span className="text-xs font-bold text-white">
                      {language === "fr" ? "Chiffrement AES-256 local & Sessions sécurisées" : "AES-256 local encryption & Secure sessions"}
                    </span>
                    <span className="text-[11px] text-zinc-400 mt-0.5">
                      {language === "fr"
                        ? "Vos identifiants et clés bancaires ne transitent jamais en clair."
                        : "Your credentials and banking keys are never stored or transmitted in plain text."}
                    </span>
                  </div>
                </Card>
              </div>
            )}

            {/* TAB 3: PRÉFÉRENCES */}
            {activeTab === "preferences" && (
              <div className="flex flex-col gap-6 max-w-2xl">
                <Card className="p-6 sm:p-8 border-white/10 bg-[#18181B] rounded-3xl shadow-xl">
                  <CardHeader className="p-0 pb-5">
                    <CardTitle className="text-base font-bold text-white">
                      {t.accounts.languagePreference}
                    </CardTitle>
                    <p className="text-xs text-zinc-400 mt-1">
                      {t.accounts.languagePreferenceDesc}
                    </p>
                  </CardHeader>
                  <CardContent className="p-0">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5 pt-2">
                      <button
                        type="button"
                        onClick={() => setLanguage("en")}
                        className={`flex items-center justify-between p-4 rounded-2xl border transition-all cursor-pointer text-left ${
                          language === "en"
                            ? "bg-indigo-600/15 border-indigo-500 text-white font-semibold shadow-sm"
                            : "bg-zinc-900 border-white/10 text-zinc-400 hover:text-white hover:border-white/20"
                        }`}
                      >
                        <div className="flex flex-col">
                          <span className="text-sm font-bold text-white">{t.accounts.english}</span>
                          <span className="text-xs text-zinc-400 mt-0.5">English</span>
                        </div>
                        {language === "en" && <Check className="w-4 h-4 text-indigo-400" />}
                      </button>

                      <button
                        type="button"
                        onClick={() => setLanguage("fr")}
                        className={`flex items-center justify-between p-4 rounded-2xl border transition-all cursor-pointer text-left ${
                          language === "fr"
                            ? "bg-indigo-600/15 border-indigo-500 text-white font-semibold shadow-sm"
                            : "bg-zinc-900 border-white/10 text-zinc-400 hover:text-white hover:border-white/20"
                        }`}
                      >
                        <div className="flex flex-col">
                          <span className="text-sm font-bold text-white">{t.accounts.french}</span>
                          <span className="text-xs text-zinc-400 mt-0.5">Français (France)</span>
                        </div>
                        {language === "fr" && <Check className="w-4 h-4 text-indigo-400" />}
                      </button>
                    </div>
                  </CardContent>
                </Card>

                {/* Application Updates Card */}
                <Card className="p-6 sm:p-8 border-white/10 bg-[#18181B] rounded-3xl shadow-xl">
                  <CardHeader className="p-0 pb-5">
                    <div className="flex items-center justify-between">
                      <CardTitle className="text-base font-bold text-white flex items-center gap-2">
                        <Sparkles className="w-4 h-4 text-indigo-400" />
                        {t.update.systemCardTitle}
                      </CardTitle>
                      {updateInfo && (
                        <Badge
                          variant="outline"
                          className={cn(
                            "text-xs px-2.5 py-0.5 font-mono font-medium border",
                            updateCheckStatus === "update_available"
                              ? "bg-indigo-500/10 text-indigo-400 border-indigo-500/20"
                              : "bg-zinc-800 text-zinc-400 border-white/5"
                          )}
                        >
                          v{updateInfo.current_version.replace(/^v/, "")}
                        </Badge>
                      )}
                    </div>
                  </CardHeader>
                  <CardContent className="p-0">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 rounded-2xl bg-zinc-900/60 border border-white/5">
                      <div className="flex flex-col">
                        <div className="flex items-center gap-2">
                          <span className="text-xs text-zinc-400">
                            {t.update.currentVersion} :
                          </span>
                          <span className="text-xs font-mono font-bold text-white">
                            {updateInfo ? `v${updateInfo.current_version.replace(/^v/, "")}` : "..."}
                          </span>
                        </div>

                        {updateCheckStatus === "up_to_date" && (
                          <div className="flex items-center gap-1.5 mt-1.5 text-xs text-emerald-400">
                            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                            <span>{t.update.upToDateDesc}</span>
                          </div>
                        )}

                        {updateCheckStatus === "update_available" && updateInfo && (
                          <div className="flex items-center gap-1.5 mt-1.5 text-xs text-indigo-300">
                            <Sparkles className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
                            <span>
                              {t.update.updateFound} : <strong className="font-mono text-white">{updateInfo.latest_version}</strong>
                            </span>
                          </div>
                        )}

                        {updateCheckStatus === "error" && (
                          <div className="flex items-center gap-1.5 mt-1.5 text-xs text-rose-400">
                            <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                            <span>{t.update.errorChecking}</span>
                          </div>
                        )}
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        {updateCheckStatus === "update_available" && (
                          <Button
                            type="button"
                            size="sm"
                            onClick={() => setIsUpdateModalOpen(true)}
                            className="text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl h-9 px-3.5 shadow-md shadow-emerald-600/20 cursor-pointer"
                          >
                            <ArrowUpCircle className="w-3.5 h-3.5 mr-1.5" />
                            <span>{t.update.downloadAndInstall}</span>
                          </Button>
                        )}

                        <Button
                          type="button"
                          size="sm"
                          onClick={handleCheckUpdate}
                          disabled={isCheckingUpdate}
                          className="text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 disabled:opacity-75 text-white rounded-xl h-9 px-3.5 shadow-md shadow-indigo-600/20 transition-all cursor-pointer"
                        >
                          <RefreshCw className={cn("w-3.5 h-3.5 mr-1.5", isCheckingUpdate && "animate-spin")} />
                          <span>{isCheckingUpdate ? t.update.checkingForUpdates : t.update.checkForUpdates}</span>
                        </Button>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                {/* Assistant IA Multi-Fournisseurs */}
                <Card className="p-6 sm:p-8 border-white/10 bg-[#18181B] rounded-3xl shadow-xl">
                  <CardHeader className="p-0 pb-5">
                    <div className="flex items-center justify-between">
                      <div className="flex flex-col">
                        <CardTitle className="text-base font-bold text-white flex items-center gap-2">
                          <Bot className="w-4 h-4 text-indigo-400" />
                          {t.assistant.preferencesCardTitle}
                        </CardTitle>
                        <p className="text-xs text-zinc-400 mt-1">
                          {t.assistant.preferencesCardDesc}
                        </p>
                      </div>
                      <Badge
                        variant="outline"
                        className={cn(
                          "text-xs px-2.5 py-0.5 font-medium border",
                          aiMode !== "disabled"
                            ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
                            : "bg-zinc-800 text-zinc-400 border-white/5"
                        )}
                      >
                        {aiMode !== "disabled"
                          ? t.assistant.preferencesEnabledBadge
                          : t.assistant.preferencesDisabledBadge}
                      </Badge>
                    </div>
                  </CardHeader>

                  <CardContent className="p-0 pt-2 flex flex-col gap-5">
                    {/* Mode Selector */}
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                      <button
                        type="button"
                        onClick={() => {
                          setAiMode("disabled")
                          handleSaveAISettings("disabled", aiProvider)
                        }}
                        className={cn(
                          "flex flex-col items-start p-3.5 rounded-2xl border transition-all text-left cursor-pointer",
                          aiMode === "disabled"
                            ? "bg-zinc-800 border-white/20 text-white font-semibold shadow-sm"
                            : "bg-zinc-900 border-white/5 text-zinc-400 hover:text-white hover:border-white/10"
                        )}
                      >
                        <span className="text-xs font-bold text-white">{t.assistant.modeDisabled}</span>
                        <span className="text-[11px] text-zinc-400 mt-0.5">Aucune IA active</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => {
                          setAiMode("local")
                          setAiProvider("ollama")
                          handleSaveAISettings("local", "ollama")
                        }}
                        className={cn(
                          "flex flex-col items-start p-3.5 rounded-2xl border transition-all text-left cursor-pointer",
                          aiMode === "local"
                            ? "bg-indigo-600/15 border-indigo-500 text-white font-semibold shadow-sm"
                            : "bg-zinc-900 border-white/5 text-zinc-400 hover:text-white hover:border-white/10"
                        )}
                      >
                        <div className="flex items-center gap-1.5">
                          <Cpu className="w-3.5 h-3.5 text-indigo-400" />
                          <span className="text-xs font-bold text-white">{t.assistant.modeLocal}</span>
                        </div>
                        <span className="text-[11px] text-zinc-400 mt-0.5">100% privé sur votre PC</span>
                      </button>

                      <button
                        type="button"
                        onClick={() => {
                          setAiMode("cloud")
                          const prov = aiProvider === "ollama" ? "openai" : aiProvider
                          setAiProvider(prov)
                          handleSaveAISettings("cloud", prov)
                        }}
                        className={cn(
                          "flex flex-col items-start p-3.5 rounded-2xl border transition-all text-left cursor-pointer",
                          aiMode === "cloud"
                            ? "bg-indigo-600/15 border-indigo-500 text-white font-semibold shadow-sm"
                            : "bg-zinc-900 border-white/5 text-zinc-400 hover:text-white hover:border-white/10"
                        )}
                      >
                        <div className="flex items-center gap-1.5">
                          <Cloud className="w-3.5 h-3.5 text-indigo-400" />
                          <span className="text-xs font-bold text-white">{t.assistant.modeCloud}</span>
                        </div>
                        <span className="text-[11px] text-zinc-400 mt-0.5">OpenAI, Claude, Mistral...</span>
                      </button>
                    </div>

                    {/* LOCAL OLLAMA CONFIGURATION */}
                    {aiMode === "local" && (
                      <div className="flex flex-col gap-4 p-4 rounded-2xl bg-zinc-900/60 border border-white/10">
                        {/* Hardware Disclaimer Notice */}
                        <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/20 flex items-start gap-3 text-xs leading-relaxed">
                          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
                          <div>
                            <span className="font-semibold block text-amber-300">
                              {t.assistant.hardwareDisclaimerTitle}
                            </span>
                            <span className="text-[11px] text-zinc-300/80">
                              {t.assistant.hardwareDisclaimerDesc}
                            </span>
                          </div>
                        </div>

                        {/* Status & Quick Action */}
                        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3.5 rounded-xl bg-zinc-900 border border-white/5">
                          <div className="flex items-center gap-2.5">
                            <span
                              className={cn(
                                "size-2.5 rounded-full shrink-0",
                                ollamaStatus?.connected ? "bg-emerald-400" : "bg-amber-400 animate-pulse"
                              )}
                            />
                            <div className="flex flex-col">
                              <span className="text-xs font-semibold text-white">
                                {ollamaStatus?.connected
                                  ? t.assistant.ollamaInstalledNotice
                                  : t.assistant.ollamaNotInstalledNotice}
                              </span>
                              <span className="text-[11px] text-zinc-400">
                                {ollamaStatus?.connected
                                  ? `Modèles détectés : ${ollamaStatus.models?.length || 0}`
                                  : "Ollama doit être installé pour faire tourner l'IA en local."}
                              </span>
                            </div>
                          </div>

                          {!ollamaStatus?.connected ? (
                            <Button
                              type="button"
                              size="sm"
                              onClick={handleInstallOllama}
                              disabled={isInstallingOllama}
                              className="text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl h-8 px-3 shrink-0 cursor-pointer"
                            >
                              <Download className="w-3.5 h-3.5 mr-1.5" />
                              <span>{isInstallingOllama ? t.assistant.installingOllama : t.assistant.installOllamaBtn}</span>
                            </Button>
                          ) : !ollamaStatus.is_model_available ? (
                            <Button
                              type="button"
                              size="sm"
                              onClick={handleDownloadStarterModel}
                              disabled={isPullingStarterModel}
                              className="text-xs font-semibold bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl h-8 px-3 shrink-0 cursor-pointer"
                            >
                              <Download className="w-3.5 h-3.5 mr-1.5" />
                              <span>{isPullingStarterModel ? `${pullProgress}%` : t.assistant.downloadStarterModelBtn}</span>
                            </Button>
                          ) : null}
                        </div>

                        {installOllamaFeedback && (
                          <div className="p-2.5 rounded-xl bg-indigo-500/10 border border-indigo-500/20 text-xs text-indigo-300">
                            {installOllamaFeedback}
                          </div>
                        )}

                        {isPullingStarterModel && (
                          <div className="space-y-1.5 p-3 rounded-xl bg-zinc-900 border border-white/5">
                            <div className="flex justify-between text-xs text-zinc-300">
                              <span>Téléchargement du modèle compact Qwen 2.5 1.5B...</span>
                              <span className="font-mono">{pullProgress}%</span>
                            </div>
                            <Progress value={pullProgress} className="h-1.5 bg-zinc-800" />
                          </div>
                        )}

                        {/* Ollama Base URL */}
                        <div className="space-y-1.5">
                          <label className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                            {t.assistant.baseUrlLabel}
                          </label>
                          <Input
                            type="text"
                            value={aiBaseUrl}
                            onChange={(e) => setAiBaseUrl(e.target.value)}
                            placeholder="http://127.0.0.1:11434"
                            className="bg-zinc-900 border-white/10 text-white text-xs h-9 rounded-xl"
                          />
                        </div>
                      </div>
                    )}

                    {/* CLOUD API KEY CONFIGURATION */}
                    {aiMode === "cloud" && (
                      <div className="flex flex-col gap-4 p-4 rounded-2xl bg-zinc-900/60 border border-white/10">
                        {/* Provider Selection */}
                        <div className="space-y-1.5">
                          <label className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                            {t.assistant.providerSelectLabel}
                          </label>
                          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                            {(
                              [
                                { id: "openai", label: "OpenAI" },
                                { id: "anthropic", label: "Claude" },
                                { id: "mistral", label: "Mistral" },
                                { id: "deepseek", label: "DeepSeek" },
                                { id: "custom", label: "Custom" },
                              ] as const
                            ).map((p) => (
                              <button
                                key={p.id}
                                type="button"
                                onClick={() => {
                                  setAiProvider(p.id)
                                  if (!aiModel || p.id !== aiProvider) {
                                    if (p.id === "openai") setAiModel("gpt-4o-mini")
                                    if (p.id === "anthropic") setAiModel("claude-3-5-haiku-latest")
                                    if (p.id === "mistral") setAiModel("mistral-small-latest")
                                    if (p.id === "deepseek") setAiModel("deepseek-chat")
                                  }
                                }}
                                className={cn(
                                  "py-2 px-3 rounded-xl text-xs font-semibold border transition-all text-center cursor-pointer",
                                  aiProvider === p.id
                                    ? "bg-indigo-600 text-white border-indigo-500 shadow-sm"
                                    : "bg-zinc-900 text-zinc-400 border-white/5 hover:text-white hover:border-white/10"
                                )}
                              >
                                {p.label}
                              </button>
                            ))}
                          </div>
                        </div>

                        {/* API Key Input */}
                        <div className="space-y-1.5">
                          <label className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                            {t.assistant.apiKeyLabel}
                          </label>
                          <div className="relative flex items-center">
                            <Input
                              type={showApiKey ? "text" : "password"}
                              value={aiApiKey}
                              onChange={(e) => setAiApiKey(e.target.value)}
                              placeholder={t.assistant.apiKeyPlaceholder}
                              className="bg-zinc-900 border-white/10 text-white text-xs h-9 rounded-xl pr-10 font-mono"
                            />
                            <button
                              type="button"
                              onClick={() => setShowApiKey(!showApiKey)}
                              className="absolute right-3 text-zinc-400 hover:text-white transition-colors cursor-pointer"
                              title={showApiKey ? "Masquer" : "Afficher"}
                            >
                              {showApiKey ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                            </button>
                          </div>
                        </div>

                        {/* Model & Base URL */}
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          <div className="space-y-1.5">
                            <label className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                              {t.assistant.modelLabel}
                            </label>
                            <Input
                              type="text"
                              value={aiModel}
                              onChange={(e) => setAiModel(e.target.value)}
                              placeholder={
                                aiProvider === "anthropic"
                                  ? "claude-3-5-haiku-latest"
                                  : aiProvider === "mistral"
                                  ? "mistral-small-latest"
                                  : aiProvider === "deepseek"
                                  ? "deepseek-chat"
                                  : "gpt-4o-mini"
                              }
                              className="bg-zinc-900 border-white/10 text-white text-xs h-9 rounded-xl font-mono"
                            />
                          </div>

                          <div className="space-y-1.5">
                            <label className="text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                              {t.assistant.baseUrlLabel}
                            </label>
                            <Input
                              type="text"
                              value={aiBaseUrl}
                              onChange={(e) => setAiBaseUrl(e.target.value)}
                              placeholder="https://api.openai.com/v1"
                              className="bg-zinc-900 border-white/10 text-white text-xs h-9 rounded-xl font-mono"
                            />
                          </div>
                        </div>

                        {/* Test Button & Feedback */}
                        <div className="flex items-center gap-3 pt-1">
                          <Button
                            type="button"
                            size="sm"
                            onClick={handleTestApiKey}
                            disabled={isTestingKey || !aiApiKey.trim()}
                            className="text-xs font-semibold bg-zinc-800 hover:bg-zinc-700 text-zinc-200 border border-white/10 rounded-xl h-8 px-3 cursor-pointer"
                          >
                            <Key className="w-3.5 h-3.5 mr-1.5 text-indigo-400" />
                            <span>{isTestingKey ? t.assistant.testingApiKey : t.assistant.testApiKeyBtn}</span>
                          </Button>

                          {testKeyFeedback && (
                            <span
                              className={cn(
                                "text-xs px-2.5 py-1 rounded-lg border",
                                testKeyFeedback.type === "success"
                                  ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
                                  : "bg-rose-500/10 text-rose-400 border-rose-500/20"
                              )}
                            >
                              {testKeyFeedback.message}
                            </span>
                          )}
                        </div>
                      </div>
                    )}

                    {/* Save Button for Local/Cloud Settings */}
                    {aiMode !== "disabled" && (
                      <div className="flex items-center justify-between pt-1 border-t border-white/5">
                        <Button
                          type="button"
                          size="sm"
                          onClick={() => handleSaveAISettings()}
                          className="text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl h-9 px-4 cursor-pointer"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5 mr-1.5" />
                          <span>{t.assistant.saveSettingsBtn}</span>
                        </Button>

                        {aiSettingsSavedFeedback && (
                          <span className="text-xs text-emerald-400 font-medium">
                            {aiSettingsSavedFeedback}
                          </span>
                        )}
                      </div>
                    )}
                  </CardContent>
                </Card>
              </div>
            )}

            {/* TAB 4: COMPTES SYNCHRONISÉS */}
            {activeTab === "banks" && (
              <div className="flex flex-col gap-6">
                {/* Actions & Summary Header */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <span className="text-xs text-zinc-400 font-mono">
                      {bankGroups.length} {language === "fr" ? `établissement${bankGroups.length > 1 ? "s" : ""} relié${bankGroups.length > 1 ? "s" : ""}` : `connected institution${bankGroups.length > 1 ? "s" : ""}`} • {accounts.length} {language === "fr" ? `compte${accounts.length > 1 ? "s" : ""} actif${accounts.length > 1 ? "s" : ""}` : `active account${accounts.length > 1 ? "s" : ""}`}
                    </span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5">
                    <Button
                      onClick={handleSyncAll}
                      disabled={isSyncingAll}
                      variant="outline"
                      size="sm"
                      className="h-9 px-3.5 gap-1.5 border-white/10 bg-zinc-900 text-zinc-200 hover:bg-zinc-800 rounded-xl cursor-pointer text-xs font-semibold"
                    >
                      <RefreshCw className={`w-3.5 h-3.5 text-indigo-400 ${isSyncingAll ? "animate-spin" : ""}`} />
                      <span>{isSyncingAll ? t.common.syncing : t.accounts.syncAll}</span>
                    </Button>

                    <Button
                      onClick={() => setIsStatementImportOpen(true)}
                      variant="outline"
                      size="sm"
                      className="h-9 px-3.5 gap-1.5 border-white/10 bg-zinc-900 text-zinc-200 hover:bg-zinc-800 rounded-xl cursor-pointer text-xs font-semibold"
                    >
                      <Upload className="w-3.5 h-3.5 text-emerald-400" />
                      <span>{t.common.import}</span>
                    </Button>

                    <Button
                      onClick={() => setIsWoobOpen(true)}
                      size="sm"
                      className="h-9 px-4 gap-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl cursor-pointer text-xs font-semibold shadow-md shadow-indigo-600/20"
                    >
                      <Plus className="w-3.5 h-3.5" />
                      <span>{t.accounts.connectBank}</span>
                    </Button>
                  </div>
                </div>

                {/* Sync Feedback Toast */}
                {syncFeedback && (
                  <div
                    className={`p-3.5 rounded-2xl border text-xs flex items-center justify-between gap-3 animate-in fade-in duration-200 ${
                      syncFeedback.type === "success"
                        ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-300"
                        : "bg-rose-500/10 border-rose-500/20 text-rose-300"
                    }`}
                  >
                    <span>{syncFeedback.message}</span>
                    <button
                      type="button"
                      onClick={() => setSyncFeedback(null)}
                      className="text-zinc-400 hover:text-white text-xs cursor-pointer font-bold"
                    >
                      {t.common.close}
                    </button>
                  </div>
                )}

                {/* Summary KPI Strip */}
                <div className="flex flex-wrap items-center gap-4 p-4 rounded-2xl bg-zinc-950/60 border border-white/5 font-mono text-xs">
                  <div className="flex items-center gap-2">
                    <span className="text-zinc-500">{t.accounts.aggregatedWealth} :</span>
                    <strong className="text-base font-bold text-white">{formatAmount(totalBalance)}</strong>
                  </div>
                  <span className="text-zinc-700 hidden sm:inline">•</span>
                  <div className="flex items-center gap-2">
                    <span className="text-zinc-500">{t.accounts.checkingDeposits} :</span>
                    <span className="font-semibold text-zinc-300">{formatAmount(checkingTotal)}</span>
                  </div>
                  <span className="text-zinc-700 hidden sm:inline">•</span>
                  <div className="flex items-center gap-2">
                    <span className="text-zinc-500">{t.accounts.savingsAndPlacements} :</span>
                    <span className="font-semibold text-emerald-400">{formatAmount(savingsTotal)}</span>
                  </div>
                </div>

                {/* Bank Institutions Cards List */}
                {bankGroups.length === 0 ? (
                  <Card className="p-12 border-white/10 bg-[#18181B] rounded-3xl text-center flex flex-col items-center justify-center gap-4">
                    <div className="p-4 rounded-3xl bg-zinc-900 border border-white/10 text-zinc-500">
                      <Building2 className="w-10 h-10 text-indigo-400" />
                    </div>
                    <div className="flex flex-col gap-1 max-w-sm">
                      <h3 className="text-base font-bold text-white">{t.accounts.noConnectedBank}</h3>
                      <p className="text-xs text-zinc-400">
                        {t.accounts.noConnectedBankDesc}
                      </p>
                    </div>
                    <Button
                      onClick={() => setIsWoobOpen(true)}
                      className="mt-2 bg-indigo-600 hover:bg-indigo-500 text-white rounded-2xl text-xs h-9 px-4 gap-2 font-semibold shadow-md shadow-indigo-600/20 cursor-pointer"
                    >
                      <Plus className="w-4 h-4" />
                      <span>{t.accounts.connectBank}</span>
                    </Button>
                  </Card>
                ) : (
                  <div className="flex flex-col gap-5">
                    {bankGroups.map((group) => (
                      <Card key={group.bankName} className="border-white/10 bg-[#18181B] rounded-3xl shadow-xl overflow-hidden">
                        {/* Bank Header */}
                        <div className="p-5 border-b border-white/5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-zinc-900/40">
                          <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-2xl bg-zinc-900 border border-white/10 flex items-center justify-center shrink-0 shadow-sm">
                              <BankLogo bankName={group.bankName} className="w-5 h-5" />
                            </div>
                            <div className="flex flex-col">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="text-base font-bold text-white">{group.bankName}</span>
                                {group.connection?.status &&
                                group.connection.status !== "connected" &&
                                group.connection.status !== "ok" &&
                                group.connection.status !== "active" ? (
                                  <Badge variant="outline" className="border-amber-500/30 bg-amber-500/10 text-amber-400 text-[10px] py-0 px-2 font-semibold">
                                    {t.syncFeedback.actionRequired}
                                  </Badge>
                                ) : (
                                  <Badge variant="outline" className="border-emerald-500/30 bg-emerald-500/10 text-emerald-400 text-[10px] py-0 px-2 font-semibold">
                                    {t.accounts.connectedBadge}
                                  </Badge>
                                )}
                                {group.connection?.last_synced_at && (
                                  <span className="text-[10px] text-zinc-500">
                                    {t.accounts.lastSynced} : {new Date(group.connection.last_synced_at).toLocaleTimeString(language === "fr" ? "fr-FR" : "en-US", { hour: "2-digit", minute: "2-digit" })}
                                  </span>
                                )}
                              </div>
                              <span className="text-xs text-zinc-400 mt-0.5">
                                {group.accounts.length} {language === "fr" ? `compte${group.accounts.length > 1 ? "s" : ""}` : `account${group.accounts.length > 1 ? "s" : ""}`}
                              </span>
                            </div>
                          </div>

                          <div className="flex items-center gap-3 self-end sm:self-auto">
                            <div className="text-right hidden sm:flex flex-col">
                              <span className="text-[11px] text-zinc-500">{t.accounts.institutionBalance}</span>
                              <span className="font-mono text-sm font-bold text-white">
                                {formatAmount(group.totalBalance)}
                              </span>
                            </div>

                            {group.connection &&
                              ((group.connection.status &&
                                group.connection.status !== "connected" &&
                                group.connection.status !== "ok" &&
                                group.connection.status !== "active") ||
                                group.connection.has_password === false) && (
                                <Button
                                  onClick={() =>
                                    handleFixSyncError({
                                      connection_id: group.connection!.id,
                                      bank_name: group.connection!.bank_name,
                                      module_name: group.connection!.module_name,
                                      login: group.connection!.login || "",
                                      backend_name: group.connection!.backend_name,
                                      status: group.connection!.status,
                                      message: t.syncFeedback.missingPasswordDesc,
                                    })
                                  }
                                  size="sm"
                                  className="bg-amber-500 hover:bg-amber-400 text-zinc-950 font-bold text-xs h-8 px-3 rounded-xl cursor-pointer shadow-sm"
                                >
                                  {t.syncFeedback.updateCredentialsBtn}
                                </Button>
                              )}

                            {group.connection && (
                              <Button
                                onClick={() => handleTestConnection(group.connection!.id)}
                                disabled={testingConnId === group.connection.id}
                                variant="ghost"
                                size="sm"
                                className="text-zinc-400 hover:text-white hover:bg-zinc-800 h-8 px-2.5 rounded-xl text-xs gap-1.5 cursor-pointer"
                                title={t.woobModal.testConnectionBtn}
                              >
                                <Activity className={`w-3.5 h-3.5 ${testingConnId === group.connection.id ? "animate-pulse text-indigo-400" : ""}`} />
                                <span className="hidden sm:inline">
                                  {testingConnId === group.connection.id ? t.woobModal.testingConnection : t.woobModal.testConnectionBtn}
                                </span>
                              </Button>
                            )}

                            <Button
                              onClick={() => setBankToDelete(group.bankName)}
                              variant="ghost"
                              size="sm"
                              className="text-zinc-500 hover:text-rose-400 hover:bg-rose-500/10 h-8 px-2.5 rounded-xl text-xs gap-1.5 cursor-pointer"
                              title={t.accounts.disconnectBank}
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                              <span className="hidden sm:inline">{t.accounts.disconnectBank}</span>
                            </Button>
                          </div>
                        </div>

                        {/* Accounts List */}
                        <div className="divide-y divide-white/5">
                          {group.accounts.map((acc) => (
                            <div
                              key={acc.id}
                              className="p-4 sm:px-6 hover:bg-white/[0.02] transition-colors flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                            >
                              <div className="flex items-center gap-3">
                                <div className="p-2 rounded-xl bg-zinc-900 border border-white/5 text-zinc-400 shrink-0">
                                  {acc.type?.toLowerCase().includes("livret") || acc.type?.toLowerCase().includes("epargne") ? (
                                    <PiggyBank className="w-4 h-4 text-emerald-400" />
                                  ) : acc.type?.toLowerCase().includes("carte") ? (
                                    <CreditCard className="w-4 h-4 text-amber-400" />
                                  ) : acc.type?.toLowerCase().includes("titre") || acc.type?.toLowerCase().includes("pea") ? (
                                    <Landmark className="w-4 h-4 text-cyan-400" />
                                  ) : (
                                    <Wallet className="w-4 h-4 text-indigo-400" />
                                  )}
                                </div>

                                <div className="flex flex-col">
                                  <div className="flex items-center gap-2 flex-wrap">
                                    <span className="text-sm font-semibold text-white">{acc.name}</span>
                                    <Badge variant="outline" className="border-white/10 bg-zinc-900 text-zinc-400 text-[10px] py-0 px-2">
                                      {acc.type || t.accounts.depositAccount}
                                    </Badge>
                                  </div>

                                  {acc.iban && (
                                    <div className="flex items-center gap-2 mt-0.5">
                                      <span className="font-mono text-[11px] text-zinc-500 tracking-wider">
                                        {acc.iban.slice(0, 4)} •••• {acc.iban.slice(-4)}
                                      </span>
                                      <button
                                        type="button"
                                        onClick={() => handleCopyIban(acc.iban!, acc.id)}
                                        className="text-zinc-500 hover:text-zinc-300 p-0.5 cursor-pointer transition-colors"
                                        title={t.accounts.copyIban}
                                      >
                                        {copiedId === acc.id ? (
                                          <Check className="w-3 h-3 text-emerald-400" />
                                        ) : (
                                          <Copy className="w-3 h-3" />
                                        )}
                                      </button>
                                      {copiedId === acc.id && (
                                        <span className="text-[10px] text-emerald-400 font-medium">
                                          {t.accounts.ibanCopied}
                                        </span>
                                      )}
                                    </div>
                                  )}
                                </div>
                              </div>

                              <div className="flex items-center justify-between sm:justify-end gap-4 w-full sm:w-auto">
                                <span className="font-mono text-sm font-bold text-white">
                                  {formatAmount(acc.balance)}
                                </span>

                                <div className="flex items-center gap-1">
                                  <Button
                                    onClick={() => handleOpenEditAccount(acc)}
                                    variant="ghost"
                                    size="sm"
                                    className="h-8 w-8 p-0 rounded-xl text-zinc-400 hover:text-white hover:bg-white/5 cursor-pointer"
                                    title={t.accounts.editAccount}
                                  >
                                    <Edit2 className="w-3.5 h-3.5" />
                                  </Button>

                                  <Button
                                    onClick={() => setAccountToDelete(acc)}
                                    variant="ghost"
                                    size="sm"
                                    className="h-8 w-8 p-0 rounded-xl text-zinc-400 hover:text-rose-400 hover:bg-rose-500/10 cursor-pointer"
                                    title={t.accounts.deleteAccount}
                                  >
                                    <Trash2 className="w-3.5 h-3.5" />
                                  </Button>
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>
                      </Card>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* TAB 5: SAUVEGARDE & DONNÉES */}
            {activeTab === "backup" && (
              <div className="flex flex-col gap-6 max-w-2xl">
                {/* Export JSON Card */}
                <Card className="p-6 border-white/10 bg-[#18181B] rounded-3xl shadow-xl flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="flex items-center gap-3.5">
                    <div className="w-10 h-10 rounded-2xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400 shrink-0">
                      <Download className="w-5 h-5" />
                    </div>
                    <div className="flex flex-col">
                      <span className="text-sm font-bold text-white">{t.accounts.jsonBackupTitle}</span>
                      <span className="text-xs text-zinc-400 mt-0.5">
                        {t.accounts.jsonBackupDesc}
                      </span>
                    </div>
                  </div>

                  <Button
                    onClick={handleExportJSON}
                    disabled={isExportingJSON}
                    className="bg-indigo-600 hover:bg-indigo-500 text-white text-xs h-10 px-5 rounded-xl cursor-pointer font-semibold shrink-0 shadow-md shadow-indigo-600/20"
                  >
                    {isExportingJSON ? t.common.loading : t.accounts.downloadBackup}
                  </Button>
                </Card>

                {exportSuccessMsg && (
                  <div className="p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
                    <Check className="w-4 h-4 shrink-0" />
                    <span>{exportSuccessMsg}</span>
                  </div>
                )}

                {/* Import JSON Card */}
                <Card className="p-6 border-white/10 bg-[#18181B] rounded-3xl shadow-xl flex flex-col gap-4">
                  <div className="flex items-center gap-3.5">
                    <div className="w-10 h-10 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-400 shrink-0">
                      <HardDrive className="w-5 h-5" />
                    </div>
                    <div className="flex flex-col">
                      <span className="text-sm font-bold text-white">{t.accounts.restoreBackupTitle}</span>
                      <span className="text-xs text-zinc-400 mt-0.5">
                        {t.accounts.restoreBackupDesc}
                      </span>
                    </div>
                  </div>

                  <input
                    type="file"
                    ref={fileInputRef}
                    onChange={handleImportFile}
                    accept=".json"
                    className="hidden"
                  />

                  <div className="flex justify-start">
                    <Button
                      onClick={() => fileInputRef.current?.click()}
                      disabled={isImportingJSON}
                      variant="outline"
                      className="border-white/10 bg-zinc-900 hover:bg-zinc-800 text-zinc-200 text-xs h-10 px-5 rounded-xl cursor-pointer font-semibold"
                    >
                      {isImportingJSON ? t.common.loading : t.accounts.selectJsonFile}
                    </Button>
                  </div>

                  {importSuccessMsg && (
                    <div className="p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex flex-col gap-1">
                      <div className="flex items-center gap-2">
                        <Check className="w-4 h-4 shrink-0" />
                        <span className="font-semibold">{importSuccessMsg}</span>
                      </div>
                      {importSummary && (
                        <span className="text-[11px] text-emerald-400/80 pl-6">
                          {importSummary.accounts} {language === "fr" ? "comptes" : "accounts"}, {importSummary.transactions} transactions, {importSummary.projects} {language === "fr" ? "projets importés" : "goals imported"}.
                        </span>
                      )}
                    </div>
                  )}

                  {importErrorMsg && (
                    <div className="p-3.5 rounded-2xl bg-rose-500/10 border border-rose-500/20 text-rose-300 text-xs">
                      {importErrorMsg}
                    </div>
                  )}
                </Card>

                {/* Auto-Sync Settings Card */}
                <Card className="p-6 border-white/10 bg-[#18181B] rounded-3xl shadow-xl">
                  <CardHeader className="p-0 pb-4">
                    <CardTitle className="text-base font-bold text-white">
                      {t.accounts.autoSyncTitle}
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="p-0">
                    <form onSubmit={handleSaveSyncSettings} className="flex flex-col gap-4">
                      {syncSettingsSuccessMsg && (
                        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs flex items-center gap-2">
                          <Check className="w-4 h-4 shrink-0" />
                          <span>{syncSettingsSuccessMsg}</span>
                        </div>
                      )}

                      <div className="flex items-center justify-between p-3.5 rounded-2xl bg-zinc-950 border border-white/5">
                        <div className="flex flex-col">
                          <span className="text-xs font-semibold text-white">{t.accounts.periodicRefresh}</span>
                          <span className="text-[11px] text-zinc-500">
                            {t.accounts.periodicRefreshDesc}
                          </span>
                        </div>
                        <label className="relative inline-flex items-center cursor-pointer">
                          <input
                            type="checkbox"
                            checked={autoSyncEnabled}
                            onChange={(e) => setAutoSyncEnabled(e.target.checked)}
                            className="sr-only peer"
                          />
                          <div className="w-11 h-6 bg-zinc-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-indigo-600"></div>
                        </label>
                      </div>

                      {autoSyncEnabled && (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1">
                          <div className="flex flex-col gap-1.5">
                            <label className="text-xs font-semibold text-zinc-400">{t.accounts.syncFrequency}</label>
                            <select
                              value={syncInterval}
                              onChange={(e) => setSyncInterval(Number(e.target.value))}
                              className="bg-zinc-900 border border-white/10 text-white rounded-xl text-xs h-10 px-3 outline-none focus:border-indigo-500 cursor-pointer"
                            >
                              <option value={6}>{t.accounts.every6Hours}</option>
                              <option value={12}>{t.accounts.every12Hours}</option>
                              <option value={24}>{t.accounts.every24Hours}</option>
                            </select>
                          </div>

                          <div className="flex flex-col gap-1.5">
                            <label className="text-xs font-semibold text-zinc-400">{t.accounts.referenceTime}</label>
                            <Input
                              type="time"
                              value={syncTime}
                              onChange={(e) => setSyncTime(e.target.value)}
                              className="bg-zinc-900 border-white/10 text-white rounded-xl text-xs h-10 focus:border-indigo-500"
                            />
                          </div>
                        </div>
                      )}

                      <div className="flex justify-end mt-2">
                        <Button
                          type="submit"
                          disabled={isSavingSyncSettings}
                          className="bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs h-10 px-5 font-semibold shadow-md shadow-indigo-600/20 cursor-pointer"
                        >
                          {isSavingSyncSettings ? t.common.loading : t.accounts.savePreferences}
                        </Button>
                      </div>
                    </form>
                  </CardContent>
                </Card>
              </div>
            )}

            {/* TAB: MCP SERVER */}
            {activeTab === "mcp" && (
              <div className="w-full">
                <McpSettings />
              </div>
            )}

            {/* TAB 6: ADMINISTRATION */}
            {activeTab === "admin" && user?.role === "admin" && (
              <div className="w-full">
                <AdminView />
              </div>
            )}
          </main>
        </div>
      </div>

      {/* MODAL: EDIT ACCOUNT */}
      <Dialog open={Boolean(editingAccount)} onOpenChange={(open) => !open && setEditingAccount(null)}>
        <DialogContent className="max-w-md p-6 bg-[#18181B] border-white/10 text-white rounded-3xl">
          <DialogHeader className="p-0 text-left">
            <DialogTitle className="text-base font-bold text-white">
              {t.accounts.editAccount}
            </DialogTitle>
          </DialogHeader>

          <div className="flex flex-col gap-4 mt-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-zinc-400">{t.accounts.accountName}</label>
              <Input
                type="text"
                value={editName}
                onChange={(e) => setEditName(e.target.value)}
                placeholder="Ex: Main Checking Account"
                className="bg-zinc-900 border-white/10 text-white rounded-xl text-xs h-10 focus:border-indigo-500"
              />
            </div>

            <div className="flex flex-col gap-1.5">
              <label className="text-xs font-semibold text-zinc-400">{t.accounts.accountType}</label>
              <select
                value={editType}
                onChange={(e) => setEditType(e.target.value)}
                className="bg-zinc-900 border border-white/10 text-white rounded-xl text-xs h-10 px-3 outline-none focus:border-indigo-500 cursor-pointer"
              >
                <option value="Compte Courant">{t.accounts.checkingType}</option>
                <option value="Livret d'Épargne">{t.accounts.savingsType}</option>
                <option value="Carte Bancaire">{t.accounts.cardType}</option>
                <option value="Compte Titres / PEA">{t.accounts.investmentType}</option>
                <option value="Assurance-Vie">{t.accounts.lifeInsuranceType}</option>
                <option value="Autre">{t.accounts.otherType}</option>
              </select>
            </div>
          </div>

          <DialogFooter className="mt-6 flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setEditingAccount(null)}
              className="border-white/10 bg-zinc-900 text-zinc-300 hover:bg-zinc-800 rounded-xl text-xs h-9 px-3.5"
            >
              {t.common.cancel}
            </Button>
            <Button
              type="button"
              onClick={handleSaveAccount}
              disabled={isSavingAccount}
              className="bg-indigo-600 hover:bg-indigo-500 text-white rounded-xl text-xs h-9 px-4 font-semibold shadow-md shadow-indigo-600/20 cursor-pointer"
            >
              {isSavingAccount ? t.common.loading : t.common.save}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* DIALOG: CONFIRM DELETE ACCOUNT */}
      <Dialog open={Boolean(accountToDelete)} onOpenChange={(open) => !open && setAccountToDelete(null)}>
        <DialogContent className="max-w-md p-6 bg-[#18181B] border-white/10 text-white rounded-3xl">
          <DialogHeader className="p-0 text-left">
            <DialogTitle className="text-base font-bold text-rose-400 flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-rose-400" />
              <span>{t.accounts.confirmDeleteAccountTitle}</span>
            </DialogTitle>
          </DialogHeader>

          <div className="py-2 text-xs text-zinc-300 leading-relaxed">
            {language === "fr" ? (
              <>
                Êtes-vous sûr de vouloir supprimer le compte <strong className="text-white">{accountToDelete?.name || accountToDelete?.bank}</strong> ({accountToDelete?.iban || accountToDelete?.type}) ?
                <br /><br />
                <span className="text-rose-400 font-medium">Toutes les transactions associées à ce compte seront également supprimées.</span>
              </>
            ) : (
              <>
                Are you sure you want to delete the account <strong className="text-white">{accountToDelete?.name || accountToDelete?.bank}</strong> ({accountToDelete?.iban || accountToDelete?.type})?
                <br /><br />
                <span className="text-rose-400 font-medium">{t.accounts.confirmDeleteAccountDesc}</span>
              </>
            )}
          </div>

          <DialogFooter className="mt-4 flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setAccountToDelete(null)}
              className="border-white/10 bg-zinc-900 text-zinc-300 hover:bg-zinc-800 rounded-xl text-xs h-9 px-3.5"
            >
              {t.common.cancel}
            </Button>
            <Button
              type="button"
              onClick={handleConfirmDeleteAccount}
              disabled={isDeleting}
              className="bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs h-9 px-4 font-semibold shadow-md shadow-rose-600/20 cursor-pointer"
            >
              {isDeleting ? t.common.loading : t.common.delete}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* DIALOG: CONFIRM DELETE BANK */}
      <Dialog open={Boolean(bankToDelete)} onOpenChange={(open) => !open && setBankToDelete(null)}>
        <DialogContent className="max-w-md p-6 bg-[#18181B] border-white/10 text-white rounded-3xl">
          <DialogHeader className="p-0 text-left">
            <DialogTitle className="text-base font-bold text-rose-400 flex items-center gap-2">
              <AlertTriangle className="w-5 h-5 text-rose-400" />
              <span>{t.accounts.confirmDeleteBankTitle}</span>
            </DialogTitle>
          </DialogHeader>

          <div className="py-2 text-xs text-zinc-300 leading-relaxed">
            {language === "fr" ? (
              <>
                Êtes-vous sûr de vouloir déconnecter <strong className="text-white">{bankToDelete}</strong> ?
                <br /><br />
                <span className="text-rose-400 font-medium">
                  Tous les sous-comptes et l&apos;ensemble des opérations rattachés à cette banque seront définitivement retirés de votre profil.
                </span>
              </>
            ) : (
              <>
                Are you sure you want to disconnect <strong className="text-white">{bankToDelete}</strong>?
                <br /><br />
                <span className="text-rose-400 font-medium">
                  {t.accounts.confirmDeleteBankDesc}
                </span>
              </>
            )}
          </div>

          <DialogFooter className="mt-4 flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              onClick={() => setBankToDelete(null)}
              className="border-white/10 bg-zinc-900 text-zinc-300 hover:bg-zinc-800 rounded-xl text-xs h-9 px-3.5"
            >
              {t.common.cancel}
            </Button>
            <Button
              type="button"
              onClick={handleConfirmDeleteBank}
              disabled={isDeleting}
              className="bg-rose-600 hover:bg-rose-500 text-white rounded-xl text-xs h-9 px-4 font-semibold shadow-md shadow-rose-600/20 cursor-pointer"
            >
              {isDeleting ? t.common.loading : t.accounts.disconnectBank}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Woob Bank Connection Flow Modal */}
      <WoobModal
        isOpen={isWoobOpen}
        onClose={() => setIsWoobOpen(false)}
        onBankConnected={loadData}
      />

      {/* Universal Bank Statement Import Modal */}
      <CsvImportModal
        isOpen={isStatementImportOpen}
        onClose={() => setIsStatementImportOpen(false)}
        onImportSuccess={loadData}
      />

      {/* Post-Import Bank Credentials Modal */}
      <ImportCredentialsModal
        isOpen={isCredentialsModalOpen}
        onClose={() => setIsCredentialsModalOpen(false)}
        pendingConnections={pendingBankConnections}
        onSuccess={loadData}
      />

      {/* Synchronization Feedback & Error Correction Modal */}
      <SyncFeedbackModal
        isOpen={isSyncResultModalOpen}
        onClose={() => setIsSyncResultModalOpen(false)}
        syncResult={syncResultModalData}
        onFixConnection={handleFixSyncError}
      />

      {/* DiceBear Line Face Avatar Picker Modal */}
      <AvatarPickerModal
        isOpen={isAvatarModalOpen}
        onClose={() => setIsAvatarModalOpen(false)}
        currentSeed={user?.avatar_seed}
        initials={initials}
        onSave={handleSaveAvatar}
      />

      {/* Application Update Action Modal */}
      <UpdateModal
        isOpen={isUpdateModalOpen}
        onClose={() => setIsUpdateModalOpen(false)}
        updateInfo={updateInfo}
      />
    </div>
  )
}
