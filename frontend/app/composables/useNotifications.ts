export function useNotifications() {
  const unread = useState<number>("notifications.unread", () => 0);
  const api = useApi();
  const auth = useAuth();

  async function refreshUnread(): Promise<number> {
    if (!auth.isAuthenticated.value) {
      unread.value = 0;
      return 0;
    }
    try {
      const response = await api.get<{ count: number }>("/api/v1/notifications/unread-count");
      unread.value = Math.max(0, Number(response.count) || 0);
    } catch {
      // Keep the last known badge on transient failures.
    }
    return unread.value;
  }

  function setUnread(count: number): void {
    unread.value = Math.max(0, Math.floor(Number.isFinite(count) ? count : 0));
  }

  function decrementUnread(): void {
    unread.value = Math.max(0, unread.value - 1);
  }

  function clearUnread(): void {
    unread.value = 0;
  }

  return { unread, refreshUnread, setUnread, decrementUnread, clearUnread };
}
