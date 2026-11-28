import type { ThemeConfig } from "antd";
import { theme as antdTheme } from "antd";

/**
 * Ant Design theme mapped to the measured console design language.
 *
 * The palette, radii and type come from the CSS custom properties in
 * globals.css; this file only feeds the values antd needs at render time.
 * Keep both in sync when a token changes.
 */

const fontFamily =
  'Inter, "PingFang SC", "Noto Sans SC", -apple-system, system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif';

const sharedTokens: ThemeConfig["token"] = {
  colorPrimary: "#5b58ff",
  colorInfo: "#5b58ff",
  colorSuccess: "#0da740",
  colorError: "#d92d20",
  colorWarning: "#f59e0b",
  colorLink: "#4b48e8",
  colorText: "#0b0c0f",
  colorTextSecondary: "#535b6b",
  colorTextTertiary: "#6b7383",
  colorTextQuaternary: "#6b7383",
  colorBorder: "#d1d7e2",
  colorBorderSecondary: "#e6e9ef",
  colorBgContainer: "#ffffff",
  colorBgElevated: "#ffffff",
  colorBgLayout: "#f9fafd",
  colorFillSecondary: "#f2f4f8",
  colorFillTertiary: "#f2f4f8",
  fontFamily,
  fontFamilyCode: "'JetBrains Mono', ui-monospace, monospace",
  fontSize: 14,
  fontSizeHeading1: 28,
  fontSizeHeading2: 20,
  fontSizeHeading3: 16,
  lineHeight: 20 / 14,
  borderRadius: 10,
  borderRadiusLG: 18,
  borderRadiusSM: 8,
  controlHeight: 36,
  controlHeightLG: 40,
  controlHeightSM: 28,
  boxShadow: "0 12px 28px rgb(11 12 15 / 0.042)",
  boxShadowSecondary: "0 12px 28px rgb(11 12 15 / 0.08)",
  wireframe: false,
};

const sharedComponents: ThemeConfig["components"] = {
  Button: {
    fontWeight: 500,
    paddingInline: 18,
    primaryShadow: "none",
    defaultShadow: "none",
    dangerShadow: "none",
  },
  Card: {
    borderRadiusLG: 18,
    paddingLG: 24,
  },
  Table: {
    headerBg: "transparent",
    headerColor: "#8e96a7",
    headerSplitColor: "transparent",
    borderColor: "#e6e9ef",
    rowHoverBg: "#f2f4f8",
    cellPaddingBlock: 12,
    cellPaddingInline: 16,
    fontSize: 13,
  },
  Modal: {
    borderRadiusLG: 24,
  },
  Drawer: {
    paddingLG: 24,
  },
  Tooltip: {
    colorBgSpotlight: "#1d2129",
    borderRadius: 6,
    fontSize: 12,
  },
  Segmented: {
    itemSelectedBg: "#ffffff",
    trackBg: "#f2f4f8",
  },
  Tabs: {
    inkBarColor: "#5b58ff",
    itemSelectedColor: "#0b0c0f",
    itemColor: "#535b6b",
    itemHoverColor: "#0b0c0f",
  },
  Layout: {
    bodyBg: "#f9fafd",
    headerBg: "#f9fafd",
    siderBg: "#f9fafd",
  },
};

export const lightTheme: ThemeConfig = {
  token: sharedTokens,
  components: sharedComponents,
};

export const darkTheme: ThemeConfig = {
  algorithm: antdTheme.darkAlgorithm,
  token: {
    ...sharedTokens,
    colorPrimary: "#7d7bff",
    colorInfo: "#7d7bff",
    colorSuccess: "#3ddc84",
    colorError: "#f97066",
    colorWarning: "#f0b357",
    colorText: "#f2f3f6",
    colorTextSecondary: "#a9b0be",
    colorTextTertiary: "#8e96a7",
    colorTextQuaternary: "#8e96a7",
    colorBorder: "#3a3e49",
    colorBorderSecondary: "#262932",
    colorBgContainer: "#17181d",
    colorBgElevated: "#1e2027",
    colorBgLayout: "#0f1014",
    colorFillSecondary: "#1e2027",
    colorFillTertiary: "#1e2027",
    colorLink: "#a5a6ff",
  },
  components: {
    ...sharedComponents,
    Table: {
      ...sharedComponents.Table,
      headerColor: "#767e8e",
      borderColor: "#262932",
      rowHoverBg: "#1e2027",
    },
    Segmented: {
      itemSelectedBg: "#262932",
      trackBg: "#17181d",
    },
    Tabs: {
      inkBarColor: "#5b58ff",
      itemSelectedColor: "#f2f3f6",
      itemColor: "#a9b0be",
      itemHoverColor: "#f2f3f6",
    },
    Layout: {
      bodyBg: "#0f1014",
      headerBg: "#0f1014",
      siderBg: "#0f1014",
    },
  },
};