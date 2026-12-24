import Aura from "@primeuix/themes/aura";
import { definePreset } from "@primeuix/themes";

/**
 * Grid & Ink — Swiss modernism for Content Hub.
 * Paper #FAF9F6, ink #111111, signal red #C6281E (darkened for AA contrast).
 * Zero radius, no shadows.
 */
const GridInk = definePreset(Aura, {
  semantic: {
    primary: {
      50: "#FDECEA",
      100: "#FAD4D0",
      200: "#F4ACA6",
      300: "#EC7F76",
      400: "#E4574C",
      500: "#C6281E",
      600: "#A51F17",
      700: "#8A1A13",
      800: "#6E1510",
      900: "#53100C",
      950: "#330806",
    },
    colorScheme: {
      light: {
        primary: {
          color: "#C6281E",
          inverseColor: "#FAF9F6",
          hoverColor: "#FFFFFF",
          activeColor: "#FAF9F6",
        },
        surface: {
          0: "#FFFFFF",
          50: "#FAF9F6",
          100: "#F1EFEA",
          200: "#DDDAD3",
          300: "#CFCBC2",
          400: "#9B978E",
          500: "#666666",
          600: "#4A4946",
          700: "#2E2D2B",
          800: "#1B1A19",
          900: "#111111",
          950: "#0A0A0A",
        },
        content: {
          background: "#FAF9F6",
          borderColor: "#DDDAD3",
          color: "#111111",
          hoverBackground: "#F1EFEA",
        },
        text: {
          color: "#111111",
          mutedColor: "#666666",
        },
        formField: {
          background: "#FAF9F6",
          borderColor: "#111111",
          hoverBorderColor: "#C6281E",
          focusBorderColor: "#C6281E",
          color: "#111111",
          placeholderColor: "#8A867F",
          disabledBackground: "#F1EFEA",
          disabledBorderColor: "#DDDAD3",
          invalidBorderColor: "#C6281E",
          invalidPlaceholderColor: "#B83A32",
          invalidColor: "#B83A32",
          borderRadius: "0px",
          paddingX: "0.75rem",
          paddingY: "0.65rem",
        },
      },
    },
    components: {
      button: {
        root: {
          borderRadius: "0px",
          paddingX: "1.1rem",
          paddingY: "0.7rem",
          gap: "0.5rem",
          fontWeight: "700",
          fontSize: "11px",
          letterSpacing: "0.1em",
          textTransform: "uppercase",
          label: { fontWeight: "700" },
          primary: {
            background: "#111111",
            hoverBackground: "#C6281E",
            activeBackground: "#A51F17",
            borderColor: "#111111",
            hoverBorderColor: "#C6281E",
            activeBorderColor: "#A51F17",
            color: "#FAF9F6",
            hoverColor: "#FAF9F6",
            activeColor: "#FAF9F6",
          },
        },
      },
      inputtext: {
        root: { borderRadius: "0px" },
      },
      textarea: {
        root: { borderRadius: "0px" },
      },
      password: {
        root: { borderRadius: "0px" },
      },
      checkbox: {
        root: {
          borderRadius: "0px",
          width: "18px",
          height: "18px",
          borderColor: "#111111",
          checkedBackground: "#C6281E",
          checkedBorderColor: "#C6281E",
          hoverBorderColor: "#C6281E",
          focusBorderColor: "#C6281E",
          checkedFocusBorderColor: "#C6281E",
          background: "#FAF9F6",
        },
      },
      dialog: {
        root: {
          background: "#FAF9F6",
          borderRadius: "0px",
          borderWidth: "1px",
          borderColor: "#111111",
          title: { fontWeight: "700" },
        },
        header: { padding: "20px 24px 10px" },
        content: { padding: "8px 24px 24px" },
      },
      message: {
        root: { borderRadius: "0px" },
      },
      paginator: {
        root: { borderRadius: "0px" },
      },
      toast: {
        root: { borderRadius: "0px" },
      },
    },
  },
});

export default {
  preset: GridInk,
  options: {
    darkModeSelector: false,
    cssLayer: false,
  },
};
