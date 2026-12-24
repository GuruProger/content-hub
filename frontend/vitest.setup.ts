import { ref, type Ref } from "vue";

const nuxtState = new Map<string, Ref<unknown>>();
const storage = new Map<string, string>();

const localStorageStub = {
  get length() {
    return storage.size;
  },
  clear() {
    storage.clear();
  },
  getItem(key: string) {
    return storage.has(key) ? (storage.get(key) as string) : null;
  },
  key(index: number) {
    return [...storage.keys()][index] ?? null;
  },
  removeItem(key: string) {
    storage.delete(key);
  },
  setItem(key: string, value: string) {
    storage.set(key, String(value));
  },
};

const globals = globalThis as Record<string, unknown>;

globals.useState = <T>(key: string, init?: () => T): Ref<T> => {
  if (!nuxtState.has(key)) {
    nuxtState.set(key, ref(init ? init() : null) as Ref<unknown>);
  }
  return nuxtState.get(key) as Ref<T>;
};

globals.useRuntimeConfig = () => ({
  public: {
    apiBase: "http://api.test",
  },
});

const hasDomWindow =
  typeof globals.window === "object" && globals.window !== null && globals.window !== localStorageStub;

if (!hasDomWindow) {
  globals.window = { localStorage: localStorageStub };
  globals.localStorage = localStorageStub;
}

// happy-dom 21 does not implement window.confirm; tests spy on it as a function.
const browserWindow = globals.window as Record<string, unknown> | undefined;
if (browserWindow && typeof browserWindow.confirm !== "function") {
  browserWindow.confirm = () => true;
}

globals.__resetNuxtState = () => {
  nuxtState.clear();
  storage.clear();
  if (hasDomWindow) {
    try {
      (globals.window as Window).localStorage.clear();
    } catch {
      // Storage can be unavailable in privacy modes.
    }
  }
};

declare global {
  // eslint-disable-next-line no-var
  var __resetNuxtState: () => void;
}
