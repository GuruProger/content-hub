import { watch } from "vue";
import { useRoute, type Router } from "vue-router";
import { isAuthProtectedPath } from "~/utils/auth-routes";

export default defineNuxtPlugin(async (nuxtApp) => {
  if (!import.meta.client) return;
  const auth = useAuth();
  const route = useRoute();
  const router = nuxtApp.$router as Router;
  await auth.init();
  watch(
    () => auth.isAuthenticated.value,
    (authenticated) => {
      if (authenticated || !isAuthProtectedPath(route.path)) return;
      void router.replace({
        path: "/login",
        query: { redirect: route.fullPath },
      });
    },
  );
});
