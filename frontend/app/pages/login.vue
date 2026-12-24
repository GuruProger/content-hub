<script setup lang="ts">
import { errorMessage, isApiError } from "~/utils/api-error";
import { safeRedirectPath } from "~/utils/format";

useHead({ title: "Sign in — Content Hub" });

const auth = useAuth();
const route = useRoute();

const username = ref("");
const password = ref("");
const submitting = ref(false);
const formError = ref("");
const fieldErrors = ref<Record<string, string>>({});

const changedNotice = computed(() => route.query.changed === "1");
const redirectTarget = computed(() => safeRedirectPath(route.query.redirect, "/"));
const registerTarget = computed(() => ({
  path: "/register",
  query: route.query.redirect ? { redirect: route.query.redirect } : {},
}));

async function submit() {
  formError.value = "";
  fieldErrors.value = {};
  if (!username.value.trim() || !password.value) {
    if (!username.value.trim()) fieldErrors.value = { ...fieldErrors.value, username: "Username is required." };
    if (!password.value) fieldErrors.value = { ...fieldErrors.value, password: "Password is required." };
    formError.value = "Enter your username and password.";
    return;
  }
  submitting.value = true;
  try {
    await auth.login(username.value, password.value);
    await navigateTo(redirectTarget.value);
  } catch (error) {
    if (isApiError(error)) {
      fieldErrors.value = error.fields || {};
      formError.value = error.message;
    } else {
      formError.value = errorMessage(error);
    }
  } finally {
    submitting.value = false;
  }
}
</script>

<template>
  <main id="main-content" tabindex="-1" class="wrap">
    <div class="auth-wrap">
      <section class="auth-aside">
        <p class="kicker">Membership</p>
        <h1>Sign in to your desk.</h1>
        <p>
          Read the latest stories, keep the conversation going in the comments, and manage the
          essays you have filed.
        </p>
      </section>

      <section class="auth-card">
        <h2>Sign in</h2>
        <p>Use your Content Hub username and password.</p>

        <div v-if="changedNotice" class="alert alert-success" role="status">
          Password changed. Please sign in again.
        </div>
        <div v-if="formError" class="alert alert-error" role="alert">{{ formError }}</div>

        <form novalidate @submit.prevent="submit">
          <div class="form-field">
            <label class="field-label" for="login-username">Username</label>
            <PrimeInputText
              id="login-username"
              v-model="username"
              autocomplete="username"
              placeholder="your_username"
              :invalid="Boolean(fieldErrors.username)"
            />
            <span v-if="fieldErrors.username" class="field-error">{{ fieldErrors.username }}</span>
          </div>
          <div class="form-field">
            <label class="field-label" for="login-password">Password</label>
            <PrimePassword
              v-model="password"
              input-id="login-password"
              :feedback="false"
              toggle-mask
              autocomplete="current-password"
              placeholder="Your password"
              :invalid="Boolean(fieldErrors.password)"
            />
            <span v-if="fieldErrors.password" class="field-error">{{ fieldErrors.password }}</span>
          </div>
          <div class="form-actions">
            <PrimeButton type="submit" label="Sign in" :loading="submitting" />
          </div>
        </form>

        <p class="auth-switch">
          New to Content Hub? <NuxtLink :to="registerTarget">Create an account</NuxtLink>
        </p>
      </section>
    </div>
  </main>
</template>
