import { Collapse, Drawer } from "antd";
import { useI18n } from "@/lib/i18n";

export interface GuideSection {
  title: string;
  items: string[];
}

interface PageGuideProps {
  open: boolean;
  onClose: () => void;
  title: string;
  sections: GuideSection[];
}

export function PageGuide({ open, onClose, title, sections }: PageGuideProps) {
  const { t } = useI18n();

  return (
    <Drawer
      title={<span style={{ fontSize: 20, lineHeight: "30px", fontWeight: 600 }}>{title}</span>}
      open={open}
      onClose={onClose}
      placement="right"
      size={420}
      styles={{
        body: { padding: "8px 24px 24px" },
        header: {
          borderBottom: "1px solid var(--color-border)",
          padding: "16px 24px",
        },
      }}
    >
      <Collapse
        defaultActiveKey={sections.map((_, i) => String(i))}
        ghost
        style={{ background: "transparent" }}
        items={sections.map((section, idx) => ({
          key: String(idx),
          label: (
            <span
              style={{
                fontSize: 14,
                lineHeight: "20px",
                fontWeight: 600,
                letterSpacing: "var(--tracking-cn)",
                color: "var(--color-text)",
              }}
            >
              {section.title}
            </span>
          ),
          children: (
            <ul
              style={{
                margin: 0,
                padding: 0,
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              {section.items.map((item, j) => (
                <li
                  key={j}
                  style={{
                    fontSize: 14,
                    lineHeight: "20px",
                    color: "var(--color-text-secondary)",
                  }}
                >
                  {item}
                </li>
              ))}
            </ul>
          ),
        }))}
      />

      <p
        style={{
          margin: "20px 0 0",
          paddingTop: 12,
          borderTop: "1px solid var(--color-border)",
          fontSize: 12,
          lineHeight: "16px",
          color: "var(--color-text-muted)",
          textAlign: "center",
        }}
      >
        {t("pageGuide.footer")}
      </p>
    </Drawer>
  );
}