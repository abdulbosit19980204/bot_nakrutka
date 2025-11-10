"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import axios from "axios";
import clsx from "clsx";
import Link from "next/link";
import { ChangeEvent, FormEvent, useMemo, useState } from "react";

type SummaryResponse = {
  total_accounts: number;
  active_jobs: number;
  pending_jobs: number;
  recent_invites: {
    job: string;
    member_username: string | null;
    status: string;
    created_at: string;
  }[];
};

type TelegramAccount = {
  id: number;
  name: string;
  phone_number: string;
  status: string;
  status_display: string;
  wait_seconds: number;
  wait_until: string | null;
  flood_wait_seconds: number;
  last_error: string;
  invites_per_hour: number;
  long_wait_threshold: number;
  is_active: boolean;
  last_used_at: string | null;
  last_login_at: string | null;
};

type AccountFormState = {
  name: string;
  phone_number: string;
  api_id: string;
  api_hash: string;
  description: string;
  invites_per_hour: string;
  long_wait_threshold: string;
};

type CreateAccountPayload = {
  name: string;
  phone_number: string;
  api_id: number;
  api_hash: string;
  description?: string;
  invites_per_hour: number;
  long_wait_threshold: number;
};

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

axios.defaults.withCredentials = true;
axios.defaults.xsrfCookieName = "csrftoken";
axios.defaults.xsrfHeaderName = "X-CSRFToken";

const getCsrfToken = (): string => {
  if (typeof document === "undefined") {
    return "";
  }
  const match = document.cookie.match(/csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
};

const fetchSummary = async (): Promise<SummaryResponse> => {
  const { data } = await axios.get<SummaryResponse>(
    `${API_BASE}/dashboard/api/summary/`,
    { withCredentials: true }
  );
  return data;
};

const fetchAccounts = async (): Promise<TelegramAccount[]> => {
  const { data } = await axios.get(`${API_BASE}/api/accounts/`, {
    withCredentials: true,
  });
  if (Array.isArray(data)) {
    return data as TelegramAccount[];
  }
  if (data?.results) {
    return data.results as TelegramAccount[];
  }
  return [];
};

const parseAxiosError = (error: unknown): string => {
  if (axios.isAxiosError(error)) {
    const data = error.response?.data;
    if (typeof data === "string") {
      return data;
    }
    if (data && typeof data === "object") {
      const detail = (data as { detail?: string }).detail;
      if (detail) {
        return detail;
      }
      const messages: string[] = [];
      for (const [key, value] of Object.entries(data)) {
        if (key === "account") {
          continue;
        }
        if (Array.isArray(value)) {
          messages.push(`${key}: ${value.join(", ")}`);
        } else if (value && typeof value === "object") {
          messages.push(`${key}: ${JSON.stringify(value)}`);
        } else if (value) {
          messages.push(`${key}: ${value}`);
        }
      }
      if (messages.length > 0) {
        return messages.join(" | ");
      }
    }
    return error.message;
  }
  return "An unexpected error occurred.";
};

const formatSeconds = (seconds: number): string => {
  if (seconds <= 0) {
    return "Ready";
  }
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  if (mins === 0) {
    return `${secs}s`;
  }
  if (mins < 60) {
    return `${mins}m ${secs.toString().padStart(2, "0")}s`;
  }
  const hours = Math.floor(mins / 60);
  const remMinutes = mins % 60;
  return `${hours}h ${remMinutes}m`;
};

export default function HomePage() {
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [accountForm, setAccountForm] = useState<AccountFormState>({
    name: "",
    phone_number: "",
    api_id: "",
    api_hash: "",
    description: "",
    invites_per_hour: "100",
    long_wait_threshold: "600",
  });
  const [codeInputs, setCodeInputs] = useState<Record<number, string>>({});
  const [passwordInputs, setPasswordInputs] = useState<Record<number, string>>({});

  const {
    data: summary,
    isLoading: summaryLoading,
    error: summaryError,
  } = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: fetchSummary,
    refetchInterval: 60_000,
  });

  const {
    data: accounts,
    isLoading: accountsLoading,
    error: accountsError,
    refetch: refetchAccounts,
  } = useQuery({
    queryKey: ["telegram-accounts"],
    queryFn: fetchAccounts,
  });

  const createAccountMutation = useMutation({
    mutationFn: (payload: CreateAccountPayload) =>
      axios.post<TelegramAccount>(`${API_BASE}/api/accounts/`, payload, {
        withCredentials: true,
        headers: { "X-CSRFToken": getCsrfToken() },
      }),
  });

  const sendCodeMutation = useMutation({
    mutationFn: (accountId: number) =>
      axios.post(`${API_BASE}/api/accounts/${accountId}/send_code/`, undefined, {
        withCredentials: true,
        headers: { "X-CSRFToken": getCsrfToken() },
      }),
  });

  const verifyCodeMutation = useMutation({
    mutationFn: (payload: { accountId: number; code: string; password?: string }) =>
      axios.post(
        `${API_BASE}/api/accounts/${payload.accountId}/verify_code/`,
        {
          code: payload.code,
          password: payload.password,
        },
        { withCredentials: true, headers: { "X-CSRFToken": getCsrfToken() } }
      ),
  });

  const handleAccountFieldChange = (
    event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>
  ) => {
    const { name, value } = event.target;
    setAccountForm((prev) => ({
      ...prev,
      [name]: value,
    }));
  };

  const handleCreateAccount = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setInfoMessage(null);
    setErrorMessage(null);

    if (!accountForm.phone_number || !accountForm.api_id || !accountForm.api_hash) {
      setErrorMessage("Phone number, API ID, and API hash are required.");
      return;
    }

    const payload: CreateAccountPayload = {
      name: accountForm.name.trim() || accountForm.phone_number.trim(),
      phone_number: accountForm.phone_number.trim(),
      api_id: Number(accountForm.api_id),
      api_hash: accountForm.api_hash.trim(),
      description: accountForm.description.trim() || undefined,
      invites_per_hour:
        Number.parseInt(accountForm.invites_per_hour, 10) || 100,
      long_wait_threshold:
        Number.parseInt(accountForm.long_wait_threshold, 10) || 600,
    };

    try {
      const response = await createAccountMutation.mutateAsync(payload);
      const newAccount = response.data;
      setAccountForm({
        name: "",
        phone_number: "",
        api_id: "",
        api_hash: "",
        description: "",
        invites_per_hour: "100",
        long_wait_threshold: "600",
      });
      setInfoMessage(
        `Account ${newAccount.name} created. Sending login code to ${newAccount.phone_number}...`
      );
      try {
        await sendCodeMutation.mutateAsync(newAccount.id);
        setInfoMessage(
          `Login code sent to ${newAccount.phone_number}. Enter the code below to finish authorization.`
        );
      } catch (sendErr) {
        setErrorMessage(parseAxiosError(sendErr));
      }
      setCodeInputs((prev) => ({ ...prev, [newAccount.id]: "" }));
      setPasswordInputs((prev) => ({ ...prev, [newAccount.id]: "" }));
    } catch (err) {
      setErrorMessage(parseAxiosError(err));
    } finally {
      await refetchAccounts();
    }
  };

  const handleCodeInputChange = (
    accountId: number,
    event: ChangeEvent<HTMLInputElement>
  ) => {
    const { value } = event.target;
    setCodeInputs((prev) => ({ ...prev, [accountId]: value }));
  };

  const handlePasswordInputChange = (
    accountId: number,
    event: ChangeEvent<HTMLInputElement>
  ) => {
    const { value } = event.target;
    setPasswordInputs((prev) => ({ ...prev, [accountId]: value }));
  };

  const handleSendCode = async (account: TelegramAccount) => {
    setInfoMessage(null);
    setErrorMessage(null);
    try {
      await sendCodeMutation.mutateAsync(account.id);
      setInfoMessage(`Code sent to ${account.phone_number}.`);
    } catch (err) {
      setErrorMessage(parseAxiosError(err));
    } finally {
      await refetchAccounts();
    }
  };

  const handleVerifySubmit = async (
    event: FormEvent<HTMLFormElement>,
    account: TelegramAccount
  ) => {
    event.preventDefault();
    setInfoMessage(null);
    setErrorMessage(null);

    const code = codeInputs[account.id];
    const password =
      account.status === "password_required"
        ? passwordInputs[account.id] || undefined
        : undefined;

    // When status is password_required, code is already verified, only password is needed
    if (account.status === "password_required") {
      if (!password) {
        setErrorMessage("Please enter the two-factor password.");
        return;
      }
    } else {
      // For code_required status, code is mandatory
      if (!code) {
        setErrorMessage("Please enter the login code.");
        return;
      }
    }

    try {
      await verifyCodeMutation.mutateAsync({
        accountId: account.id,
        code: code || "", // Send empty code if password_required
        password,
      });
      setInfoMessage(`Account ${account.name} authorized successfully.`);
      setCodeInputs((prev) => ({ ...prev, [account.id]: "" }));
      setPasswordInputs((prev) => ({ ...prev, [account.id]: "" }));
      await refetchAccounts();
    } catch (err) {
      // Check if it's a 2FA required error (403)
      if (axios.isAxiosError(err) && err.response?.status === 403) {
        const data = err.response.data;
        if (
          typeof data === "object" &&
          data !== null &&
          "detail" in data &&
          typeof data.detail === "string" &&
          data.detail.toLowerCase().includes("two-factor")
        ) {
          // 2FA required - don't clear code, show info message, refetch to get updated status
          setInfoMessage(
            `Code verified. Two-factor password required for ${account.name}.`
          );
          await refetchAccounts();
          return;
        }
      }
      // For other errors, show error message
      setErrorMessage(parseAxiosError(err));
      await refetchAccounts();
    }
  };

  const summaryCards = useMemo(
    () => [
      { label: "Accounts", value: summary?.total_accounts ?? 0 },
      { label: "Active Jobs", value: summary?.active_jobs ?? 0 },
      { label: "Pending Jobs", value: summary?.pending_jobs ?? 0 },
      {
        label: "Recent Invites",
        value: summary?.recent_invites?.length ?? 0,
      },
    ],
    [summary]
  );

  return (
    <main className="min-h-screen bg-surface text-slate-100">
      <div className="flex items-center justify-between px-8 py-6 border-b border-slate-800 bg-surface-muted/80 backdrop-blur">
        <div>
          <h1 className="text-2xl font-semibold">Telegram Control Center</h1>
          <p className="text-slate-400">
            Monitor exports, invites, and waiting windows in real time.
          </p>
        </div>
        <Link
          href="http://localhost:8000/admin/"
          className="rounded-lg bg-indigo-500 px-4 py-2 text-sm font-medium shadow-lg shadow-indigo-500/30 transition hover:bg-indigo-400"
        >
          Open Admin
        </Link>
      </div>

      <section className="grid gap-6 p-8 md:grid-cols-2 xl:grid-cols-4">
        {summaryCards.map(({ label, value }) => (
          <article
            key={label}
            className={clsx(
              "rounded-2xl border border-slate-800 bg-surface-muted/60 p-6 shadow-xl shadow-black/20",
              label === "Active Jobs" ? "text-indigo-300" : "text-slate-200"
            )}
          >
            <p className="text-sm text-slate-400">{label}</p>
            <p className="mt-2 text-3xl font-semibold">{value}</p>
          </article>
        ))}
      </section>

      <section className="grid gap-6 px-8 pb-12 xl:grid-cols-3">
        <article className="rounded-2xl border border-slate-800 bg-surface-muted/60 p-6 shadow-xl shadow-black/20 xl:col-span-2">
          <header className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-slate-200">
              Recent Invites
            </h2>
            <span className="text-sm text-slate-500">
              Updated every minute
            </span>
          </header>
          <div className="mt-4 space-y-4">
            {summaryLoading && <p className="text-slate-400">Loading…</p>}
            {summaryError && (
              <p className="text-rose-400">
                Failed to load: {(summaryError as Error).message}
              </p>
            )}
            {!summaryLoading &&
              !summaryError &&
              (summary?.recent_invites?.length ?? 0) === 0 && (
                <p className="text-slate-500">No invites yet.</p>
              )}
            {summary?.recent_invites?.map((invite) => (
              <div
                key={`${invite.job}-${invite.member_username}-${invite.created_at}`}
                className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/40 px-4 py-3"
              >
                <div>
                  <p className="font-medium text-slate-200">
                    {invite.member_username ?? "ID hidden"}
                  </p>
                  <p className="text-sm text-slate-500">{invite.job}</p>
                </div>
                <span className="rounded-full bg-emerald-500/10 px-3 py-1 text-xs font-semibold text-emerald-300">
                  {invite.status}
                </span>
              </div>
            ))}
          </div>
        </article>
        <article className="rounded-2xl border border-slate-800 bg-surface-muted/60 p-6 shadow-xl shadow-black/20">
          <h2 className="text-lg font-semibold text-slate-200">
            Quick Links
          </h2>
          <ul className="mt-4 space-y-3 text-sm text-slate-300">
            <li>
              <Link
                href="http://localhost:8000/dashboard/"
                className="text-indigo-300 hover:text-indigo-200"
              >
                Open Django Dashboard
              </Link>
            </li>
            <li>
              <Link
                href="http://localhost:8000/api/docs/"
                className="text-indigo-300 hover:text-indigo-200"
              >
                Explore API Docs
              </Link>
            </li>
          </ul>
        </article>
      </section>

      <section className="px-8 pb-12">
        <article className="rounded-2xl border border-slate-800 bg-surface-muted/60 p-6 shadow-xl shadow-black/20">
          <header className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-semibold text-slate-200">
                Telegram Accounts
              </h2>
              <p className="text-sm text-slate-500">
                Manage sessions, flood waits, and authorization flow.
              </p>
            </div>
          </header>

          <div className="mt-6 rounded-2xl border border-slate-800 bg-slate-900/40 p-6">
            <h3 className="text-base font-semibold text-slate-200">
              Register New Account
            </h3>
            <p className="text-sm text-slate-500">
              Provide the Telegram API credentials for the user account. A login
              code will be sent automatically after creation.
            </p>

            <form
              className="mt-4 grid gap-4 md:grid-cols-2"
              onSubmit={handleCreateAccount}
            >
              <label className="grid gap-1 text-sm">
                <span className="text-slate-400">Display Name</span>
                <input
                  className="rounded-xl border border-slate-800 bg-surface-muted/80 px-3 py-2 text-slate-100 focus:border-indigo-500 focus:outline-none"
                  name="name"
                  value={accountForm.name}
                  onChange={handleAccountFieldChange}
                  placeholder="Optional label"
                />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-slate-400">Phone Number</span>
                <input
                  className="rounded-xl border border-slate-800 bg-surface-muted/80 px-3 py-2 text-slate-100 focus:border-indigo-500 focus:outline-none"
                  name="phone_number"
                  value={accountForm.phone_number}
                  onChange={handleAccountFieldChange}
                  placeholder="+998..."
                  required
                />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-slate-400">API ID</span>
                <input
                  className="rounded-xl border border-slate-800 bg-surface-muted/80 px-3 py-2 text-slate-100 focus:border-indigo-500 focus:outline-none"
                  name="api_id"
                  value={accountForm.api_id}
                  onChange={handleAccountFieldChange}
                  type="number"
                  required
                />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-slate-400">API Hash</span>
                <input
                  className="rounded-xl border border-slate-800 bg-surface-muted/80 px-3 py-2 text-slate-100 focus:border-indigo-500 focus:outline-none"
                  name="api_hash"
                  value={accountForm.api_hash}
                  onChange={handleAccountFieldChange}
                  required
                />
              </label>
              <label className="grid gap-1 text-sm md:col-span-2">
                <span className="text-slate-400">Description</span>
                <textarea
                  className="rounded-xl border border-slate-800 bg-surface-muted/80 px-3 py-2 text-slate-100 focus:border-indigo-500 focus:outline-none"
                  name="description"
                  value={accountForm.description}
                  onChange={handleAccountFieldChange}
                  rows={2}
                  placeholder="Optional notes"
                />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-slate-400">Invites per Hour</span>
                <input
                  className="rounded-xl border border-slate-800 bg-surface-muted/80 px-3 py-2 text-slate-100 focus:border-indigo-500 focus:outline-none"
                  name="invites_per_hour"
                  value={accountForm.invites_per_hour}
                  onChange={handleAccountFieldChange}
                  type="number"
                  min={1}
                />
              </label>
              <label className="grid gap-1 text-sm">
                <span className="text-slate-400">Flood Wait Threshold (s)</span>
                <input
                  className="rounded-xl border border-slate-800 bg-surface-muted/80 px-3 py-2 text-slate-100 focus:border-indigo-500 focus:outline-none"
                  name="long_wait_threshold"
                  value={accountForm.long_wait_threshold}
                  onChange={handleAccountFieldChange}
                  type="number"
                  min={60}
                />
              </label>
              <div className="md:col-span-2">
                <button
                  type="submit"
                  className="rounded-xl bg-indigo-500 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-indigo-500/30 transition hover:bg-indigo-400"
                  disabled={createAccountMutation.isPending}
                >
                  {createAccountMutation.isPending ? "Creating..." : "Create & Send Code"}
                </button>
              </div>
            </form>
          </div>

          {infoMessage && (
            <div className="mt-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-emerald-200">
              {infoMessage}
            </div>
          )}
          {errorMessage && (
            <div className="mt-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-rose-200">
              {errorMessage}
            </div>
          )}
          {accountsError && !errorMessage && (
            <div className="mt-4 rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-rose-200">
              {parseAxiosError(accountsError)}
            </div>
          )}

          <div className="mt-6 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-800 text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-2 text-left">Account</th>
                  <th className="px-4 py-2 text-left">Status</th>
                  <th className="px-4 py-2 text-left">Wait</th>
                  <th className="px-4 py-2 text-left">Invites/hr</th>
                  <th className="px-4 py-2 text-left">Last Used</th>
                  <th className="px-4 py-2 text-left">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 text-slate-200">
                {accountsLoading && (
                  <tr>
                    <td colSpan={6} className="px-4 py-4 text-center text-slate-400">
                      Loading accounts…
                    </td>
                  </tr>
                )}
                {!accountsLoading && (accounts?.length ?? 0) === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-4 text-center text-slate-500">
                      No accounts yet. Create one via Django admin or API.
                    </td>
                  </tr>
                )}
                {accounts?.map((account) => (
                  <tr key={account.id}>
                    <td className="px-4 py-3">
                      <div className="font-medium">{account.name}</div>
                      <div className="text-xs text-slate-500">
                        {account.phone_number}
                      </div>
                      {account.last_error && (
                        <div className="mt-1 text-xs text-rose-300">
                          {account.last_error}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={clsx(
                          "rounded-full px-3 py-1 text-xs font-semibold",
                          account.status === "ready"
                            ? "bg-emerald-500/10 text-emerald-300"
                            : account.status === "waiting"
                            ? "bg-amber-500/10 text-amber-300"
                            : account.status === "error"
                            ? "bg-rose-500/10 text-rose-300"
                            : "bg-slate-500/10 text-slate-300"
                        )}
                      >
                        {account.status_display}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-sm text-slate-400">
                      {account.wait_seconds > 0
                        ? formatSeconds(account.wait_seconds)
                        : "—"}
                    </td>
                    <td className="px-4 py-3 text-sm text-slate-400">
                      {account.invites_per_hour}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500">
                      {account.last_used_at
                        ? new Date(account.last_used_at).toLocaleString()
                        : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          onClick={() => handleSendCode(account)}
                          className="rounded-lg bg-indigo-500/20 px-3 py-2 text-xs font-semibold text-indigo-200 transition hover:bg-indigo-500/30"
                        >
                          Send Code
                        </button>
                        {(account.status === "code_required" ||
                          account.status === "password_required") && (
                          <form
                            className="flex flex-col gap-2"
                            onSubmit={(event) => handleVerifySubmit(event, account)}
                          >
                            {account.status === "code_required" && (
                              <input
                                className="rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
                                placeholder="Login code"
                                value={codeInputs[account.id] ?? ""}
                                onChange={(event) =>
                                  handleCodeInputChange(account.id, event)
                                }
                                required
                              />
                            )}
                            {account.status === "password_required" && (
                              <input
                                className="rounded-lg border border-slate-800 bg-slate-900/60 px-3 py-2 text-xs text-slate-100 focus:border-indigo-500 focus:outline-none"
                                placeholder="Two-factor password"
                                type="password"
                                value={passwordInputs[account.id] ?? ""}
                                onChange={(event) =>
                                  handlePasswordInputChange(account.id, event)
                                }
                                required
                              />
                            )}
                            <button
                              type="submit"
                              className="rounded-lg bg-emerald-500/20 px-3 py-2 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/30"
                              disabled={verifyCodeMutation.isPending}
                            >
                              {verifyCodeMutation.isPending ? "Verifying..." : "Verify"}
                            </button>
                          </form>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </article>
      </section>
    </main>
  );
}

