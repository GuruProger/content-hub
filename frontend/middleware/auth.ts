export default defineNuxtRouteMiddleware(async (to) => {
  if (!import.meta.client) return;
  const auth = useAuth();
  await auth.init();
  if (!auth.isAuthenticated.value) {
    return navigateTo({ path: "/login", query: { redirect: to.fullPath } });
  }
});
