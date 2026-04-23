# UI Human Factors Optimization — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Optimize the UI for reduced visual fatigue by correcting font sizes (24px → 14px), softening colors (#00d4ff → #5EB5CC), and adding a collapsible sidebar — all with minimal structural changes.

**Architecture:** Modify 4 style sources (main.tsx theme tokens, App.css variables, CptPage.css, SourceCodePage.css) and 2 layout components (App.tsx for sidebar collapse, all pages for inline fontSize overrides). No new dependencies or files needed.

**Tech Stack:** React 19, Ant Design 6 (theme tokens), CSS custom properties, TypeScript

---

## File Structure

| Action | File | Responsibility |
|--------|------|---------------|
| Modify | `frontend/src/main.tsx` | Ant Design theme token overrides (colors, fontSize) |
| Modify | `frontend/src/App.css` | CSS custom properties, header, sider, scrollbar |
| Modify | `frontend/src/App.tsx` | Collapsible sidebar (collapsed state, toggle) |
| Modify | `frontend/src/pages/CptPage.css` | Matrix cell sizing and font sizes |
| Modify | `frontend/src/pages/SourceCodePage.css` | IDE font sizes and Catppuccin→global colors |
| Modify | `frontend/src/pages/CapabilityPage.tsx` | Inline fontSize overrides |
| Modify | `frontend/src/pages/ScenarioPage.tsx` | Inline fontSize overrides |
| Modify | `frontend/src/pages/TacticsPage.tsx` | Inline fontSize overrides |
| Modify | `frontend/src/pages/SolvePage.tsx` | Inline fontSize overrides |
| Modify | `frontend/src/pages/CptPage.tsx` | Inline fontSize overrides |
| Modify | `frontend/src/pages/SourceCodePage.tsx` | Inline fontSize overrides |

---

### Task 1: Update Ant Design Theme Tokens (main.tsx)

**Files:**
- Modify: `frontend/src/main.tsx`

- [ ] **Step 1: Update the darkTheme token block**

Replace the entire `darkTheme` object in `frontend/src/main.tsx` with:

```typescript
const darkTheme = {
  algorithm: theme.darkAlgorithm,
  token: {
    colorPrimary: '#5EB5CC',
    colorBgContainer: '#151a28',
    colorBgElevated: '#1e2536',
    colorBgLayout: '#1a1f2e',
    colorBorder: '#2a3345',
    colorBorderSecondary: '#222b3a',
    colorText: '#d0d7e2',
    colorTextSecondary: '#8a95a8',
    colorTextTertiary: '#5a6577',
    colorSplit: '#2a3345',
    borderRadius: 6,
    fontSize: 14,
  },
  components: {
    Layout: {
      headerBg: '#151a28',
      siderBg: '#151a28',
      bodyBg: '#1a1f2e',
    },
    Menu: {
      darkItemBg: '#151a28',
      darkItemSelectedBg: 'rgba(94, 181, 204, 0.1)',
      darkItemSelectedColor: '#5EB5CC',
      darkItemHoverBg: 'rgba(94, 181, 204, 0.06)',
      darkItemColor: '#8a95a8',
    },
    Card: {
      colorBgContainer: '#151a28',
      colorBorderSecondary: '#2a3345',
    },
    Table: {
      headerBg: '#151a28',
      headerColor: '#8a95a8',
      rowHoverBg: 'rgba(94, 181, 204, 0.06)',
      colorBgContainer: '#151a28',
      borderColor: '#2a3345',
    },
    Modal: {
      contentBg: '#151a28',
      headerBg: '#151a28',
    },
    Drawer: {
      colorBgElevated: '#151a28',
    },
    Tabs: {
      inkBarColor: '#5EB5CC',
      itemActiveColor: '#5EB5CC',
      itemSelectedColor: '#5EB5CC',
      itemHoverColor: '#7cc8d9',
    },
    Input: {
      colorBgContainer: '#1e2536',
      activeBorderColor: '#5EB5CC',
    },
    Select: {
      colorBgContainer: '#1e2536',
      optionSelectedBg: 'rgba(94, 181, 204, 0.12)',
    },
    InputNumber: {
      colorBgContainer: '#1e2536',
      activeBorderColor: '#5EB5CC',
    },
  },
}
```

- [ ] **Step 2: Verify the file renders without errors**

Run: `cd frontend && npx tsc --noEmit`
Expected: no type errors

- [ ] **Step 3: Commit**

```bash
git add frontend/src/main.tsx
git commit -m "refactor(ui): update Ant Design theme tokens — fontSize 14px, softer palette"
```

---

### Task 2: Update CSS Custom Properties (App.css)

**Files:**
- Modify: `frontend/src/App.css`

- [ ] **Step 1: Replace `:root` CSS variables block**

Replace the entire `:root { ... }` block (lines 1–41) with:

```css
/* ===== Dark Tech Theme — CSS Variables ===== */
:root {
  /* Surfaces */
  --bg-base:       #1a1f2e;
  --bg-elevated:   #151a28;
  --bg-surface:    #1e2536;
  --bg-overlay:    #1e2536;
  --bg-hover:      #252d3e;
  --bg-selected:   rgba(94, 181, 204, 0.08);

  /* Borders */
  --border-primary:  #2a3345;
  --border-subtle:   #222b3a;
  --border-accent:   rgba(94, 181, 204, 0.25);

  /* Text */
  --text-primary:   #d0d7e2;
  --text-secondary: #8a95a8;
  --text-muted:     #5a6577;
  --text-accent:    #5EB5CC;

  /* Accent */
  --accent-cyan:       #5EB5CC;
  --accent-cyan-dim:   #4a9aaf;
  --accent-cyan-bg:    rgba(94, 181, 204, 0.08);

  /* Status */
  --color-success: #4ade80;
  --color-warning: #fbbf24;
  --color-danger:  #f87171;
  --color-info:    #60a5fa;

  /* Shadows */
  --shadow-card:  0 2px 8px rgba(0, 0, 0, 0.3);
  --shadow-glow:  0 0 8px rgba(94, 181, 204, 0.1);

  /* Scrollbar */
  --scrollbar-track:       #1a1f2e;
  --scrollbar-thumb:       #2a3345;
  --scrollbar-thumb-hover: #354055;
}
```

- [ ] **Step 2: Fix base font-size in html/body rule**

Replace lines 50–56 (the `html, body, #root` block):

```css
html, body, #root {
  width: 100%;
  height: 100%;
  background: var(--bg-base);
  color: var(--text-primary);
  font-size: 14px;
}
```

- [ ] **Step 3: Update app-header styles**

Replace the `.app-header` and `.app-header h1` blocks (lines 82–102):

```css
.app-header {
  display: flex;
  align-items: center;
  padding: 0 16px;
  height: 44px;
  background: var(--bg-elevated) !important;
  border-bottom: 1px solid var(--border-primary);
  box-shadow: none;
}

.app-header h1 {
  color: var(--text-accent);
  margin: 0;
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.5px;
  text-shadow: none;
}

.app-header .version-tag {
  font-size: 11px;
  color: var(--text-secondary);
  margin-left: 8px;
}
```

- [ ] **Step 4: Update app-content styles**

Replace the `.app-content` block:

```css
.app-content {
  margin: 8px;
  padding: 12px;
  background: var(--bg-base);
  min-height: 360px;
  border-radius: 6px;
}
```

- [ ] **Step 5: Update sider styles for collapsible sidebar**

Replace the `.app-sider` block and add collapsed state:

```css
.app-sider {
  border-right: 1px solid var(--border-primary) !important;
  transition: width 0.2s ease;
}

.app-sider .ant-menu {
  height: 100%;
  border-right: none;
}

.app-sider .ant-menu-item {
  border-left: 2px solid transparent;
}

.app-sider .ant-menu-item-selected {
  border-left-color: var(--text-accent);
}
```

- [ ] **Step 6: Update Ant Design dark overrides**

Replace the hover/spin/card overrides using new variables:

```css
/* Card border on hover */
.ant-card {
  border-color: var(--border-primary);
  transition: border-color 0.2s ease, box-shadow 0.2s ease;
}

.ant-card:hover {
  border-color: var(--border-accent);
}

/* Tag adjustments for dark bg */
.ant-tag {
  border-color: transparent;
}

/* Table cell borders */
.ant-table-cell {
  border-color: var(--border-subtle) !important;
}

/* Spin overlay */
.ant-spin-nested-loading > .ant-spin-container::after {
  background: rgba(26, 31, 46, 0.6);
}

/* Empty state text */
.ant-empty-description {
  color: var(--text-muted);
}

/* Form labels */
.ant-form-item-label > label {
  color: var(--text-secondary);
}

/* Popconfirm */
.ant-popconfirm .ant-popover-inner {
  background: var(--bg-overlay);
}

/* Timeline */
.ant-timeline .ant-timeline-item-tail {
  border-color: var(--border-primary);
}

/* Badge */
.ant-badge .ant-badge-count {
  box-shadow: none;
}

/* Utility: glow border */
.glow-border {
  border: 1px solid var(--border-accent);
  box-shadow: var(--shadow-glow);
}
```

- [ ] **Step 7: Commit**

```bash
git add frontend/src/App.css
git commit -m "refactor(ui): update CSS variables — softer palette, 14px base, compact header"
```

---

### Task 3: Collapsible Sidebar (App.tsx)

**Files:**
- Modify: `frontend/src/App.tsx`

- [ ] **Step 1: Add collapsed state and toggle**

Replace the entire `App.tsx` content with:

```tsx
import React, { useState } from 'react'
import { Routes, Route, Navigate, useNavigate, useLocation } from 'react-router-dom'
import { Layout, Menu } from 'antd'
import {
  AppstoreOutlined,
  SettingOutlined,
  DatabaseOutlined,
  NodeIndexOutlined,
  ThunderboltOutlined,
  CodeOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
} from '@ant-design/icons'
import CapabilityPage from './pages/CapabilityPage'
import ScenarioPage from './pages/ScenarioPage'
import TacticsPage from './pages/TacticsPage'
import CptPage from './pages/CptPage'
import SolvePage from './pages/SolvePage'
import SourceCodePage from './pages/SourceCodePage'
import './App.css'

const { Header, Sider, Content } = Layout

const MENU_ITEMS = [
  { key: '/capability', icon: <AppstoreOutlined />, label: '能力包输入解析' },
  { key: '/scenario', icon: <SettingOutlined />, label: '博弈场景配置' },
  { key: '/tactics', icon: <DatabaseOutlined />, label: '战法库管理' },
  { key: '/cpt', icon: <NodeIndexOutlined />, label: '贝叶斯CPT表管理' },
  { key: '/solve', icon: <ThunderboltOutlined />, label: '智能博弈模型求解' },
  { key: '/source', icon: <CodeOutlined />, label: '博弈模型源代码' },
]

const App: React.FC = () => {
  const navigate = useNavigate()
  const location = useLocation()
  const [collapsed, setCollapsed] = useState(false)

  const handleMenuClick = ({ key }: { key: string }) => {
    navigate(key)
  }

  return (
    <Layout className="app-layout">
      <Header className="app-header">
        <h1>智能博弈模型系统</h1>
        <span className="version-tag">v0.1</span>
      </Header>
      <Layout>
        <Sider
          className="app-sider"
          width={200}
          collapsedWidth={64}
          collapsible
          collapsed={collapsed}
          onCollapse={setCollapsed}
          trigger={null}
          theme="dark"
        >
          <div style={{
            display: 'flex',
            justifyContent: collapsed ? 'center' : 'flex-end',
            padding: '8px',
            borderBottom: '1px solid var(--border-primary)',
          }}>
            <span
              style={{ cursor: 'pointer', color: 'var(--text-secondary)', fontSize: 14 }}
              onClick={() => setCollapsed(c => !c)}
            >
              {collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            </span>
          </div>
          <Menu
            mode="inline"
            selectedKeys={[location.pathname]}
            items={MENU_ITEMS}
            onClick={handleMenuClick}
            style={{ height: 'calc(100% - 41px)' }}
          />
        </Sider>
        <Content className="app-content">
          <Routes>
            <Route path="/capability" element={<CapabilityPage />} />
            <Route path="/scenario" element={<ScenarioPage />} />
            <Route path="/tactics" element={<TacticsPage />} />
            <Route path="/cpt" element={<CptPage />} />
            <Route path="/solve" element={<SolvePage />} />
            <Route path="/source" element={<SourceCodePage />} />
            <Route path="*" element={<Navigate to="/capability" replace />} />
          </Routes>
        </Content>
      </Layout>
    </Layout>
  )
}

export default App
```

- [ ] **Step 2: Verify no type errors**

Run: `cd frontend && npx tsc --noEmit`
Expected: PASS

- [ ] **Step 3: Commit**

```bash
git add frontend/src/App.tsx
git commit -m "refactor(ui): add collapsible sidebar with fold/unfold toggle"
```

---

### Task 4: Fix CptPage.css Font Sizes and Dimensions

**Files:**
- Modify: `frontend/src/pages/CptPage.css`

- [ ] **Step 1: Update all font sizes and dimensions**

Apply these replacements across the entire file:

| Selector | Property | Old | New |
|----------|----------|-----|-----|
| `.cpt-info-bar` | font-size | 22px | 13px |
| `.cpt-info-arrow` | font-size | 24px | 14px |
| `.cpt-legend-item` | font-size | 20px | 12px |
| `.cpt-matrix` | font-size | 24px | 13px |
| `.cpt-corner` | min/max-width | 240px | 180px |
| `.cpt-corner` | height | 80px | 56px |
| `.cpt-corner-from` | font-size | 22px | 12px |
| `.cpt-corner-to` | font-size | 22px | 12px |
| `.cpt-col-header` | min/max-width | 100px | 80px |
| `.cpt-col-header` | height | 80px | 56px |
| `.cpt-col-header > span` | max-height | 72px | 48px |
| `.cpt-col-header > span` | font-size | 22px | 12px |
| `.cpt-col-header > span` | line-height | 28px | 16px |
| `.cpt-row-header` | min/max-width | 240px | 180px |
| `.cpt-row-header` | height | 48px | 36px |
| `.cpt-row-header` | font-size | 22px | 12px |
| `.cpt-row-header > span` | max-width | 212px | 160px |
| `.cpt-cell` | min/max-width | 100px | 80px |
| `.cpt-cell` | height | 48px | 36px |
| `.cpt-cell-self-val` | font-size | 24px | 13px |
| `.cpt-cell-self-val` | line-height | 48px | 36px |
| `.cpt-cell-input` | height | 48px | 36px |
| `.cpt-cell-input .ant-input-number-input` | font-size | 24px | 13px |
| `.cpt-cell-input .ant-input-number-input` | height | 48px | 36px |
| `.cpt-cell-input .ant-input-number-input` | line-height | 48px | 36px |

Also update hover box-shadow from `rgba(0, 212, 255, 0.4)` to `rgba(94, 181, 204, 0.4)`.

Also update `.cpt-cell-self` background from `rgba(0, 212, 255, 0.12)` to `rgba(94, 181, 204, 0.12)`.

Also update `.cpt-cell-self-val` color from `#80d8ff` to `#7cc8d9`.

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/CptPage.css
git commit -m "refactor(ui): compact CptPage matrix — smaller cells, 13px font"
```

---

### Task 5: Fix SourceCodePage.css — Unify with Global Theme

**Files:**
- Modify: `frontend/src/pages/SourceCodePage.css`

- [ ] **Step 1: Apply color and font-size replacements across the entire file**

Global color replacements (apply to all occurrences):

| Old | New | Description |
|-----|-----|-------------|
| `#1e1e2e` | `var(--bg-base, #1a1f2e)` | Editor/page background |
| `#181825` | `var(--bg-elevated, #151a28)` | Tab bar, sidebar, breadcrumb, statusbar bg |
| `#313244` | `var(--border-primary, #2a3345)` | Borders |
| `#45475a` | `var(--border-subtle, #222b3a)` | Subtle borders, muted elements |
| `#89b4fa` | `var(--text-accent, #5EB5CC)` | Accent/highlight color |
| `#a6e3a1` | `var(--color-success, #4ade80)` | Save button, py file color |
| `#cdd6f4` | `var(--text-primary, #d0d7e2)` | Primary text |
| `#6c7086` | `var(--text-secondary, #8a95a8)` | Secondary text |
| `#585b70` | `var(--text-muted, #5a6577)` | Muted text |
| `#a6adc8` | `#b0b8c8` | Slightly muted text in tree |
| `#fab387` | `#e8956a` | Modified dot, softer orange |
| `rgba(137, 180, 250, 0.08)` | `rgba(94, 181, 204, 0.08)` | Hover backgrounds |
| `rgba(137, 180, 250, 0.15)` | `rgba(94, 181, 204, 0.15)` | Selected backgrounds |
| `rgba(137, 180, 250, 0.06)` | `rgba(94, 181, 204, 0.06)` | Subtle highlight |
| `rgba(137, 180, 250, 0.2)` | `rgba(94, 181, 204, 0.2)` | Minimap |
| `rgba(166, 227, 161, 0.1)` | `rgba(74, 222, 128, 0.1)` | Save btn bg |
| `rgba(166, 227, 161, 0.2)` | `rgba(74, 222, 128, 0.2)` | Save btn hover |
| `rgba(30, 30, 46, 0.8)` | `rgba(26, 31, 46, 0.8)` | Loading overlay |

Font-size replacements:

| Selector | Old | New |
|----------|-----|-----|
| `.ide-tab` | 22px | 13px |
| `.ide-action-btn` | 28px | 16px |
| `.ide-action-btn.save-btn` | 22px | 13px |
| `.ide-sidebar-title` | 20px | 11px |
| `.tree-chevron` | 32px | 14px |
| `.tree-icon` | 28px | 15px |
| `.tree-item-name` | 24px | 13px |
| `.tree-item-badge` | 32px | 11px |
| `.ide-breadcrumb-item` | 22px | 12px |
| `.ide-breadcrumb-sep` | 32px | 12px |
| `.ide-line-number` | 22px | 12px |
| `.ide-code-content` | 24px | 14px |
| `.ide-code-content` line-height | 32px | 22px |
| `.ide-line-number` height/line-height | 32px | 22px |
| `.ide-welcome-icon` | 64px | 48px |
| `.ide-welcome-title` | 32px | 18px |
| `.ide-welcome-hint` | 24px | 13px |
| `.ide-shortcut-row` | 22px | 12px |
| `.ide-shortcut-key` | 20px | 11px |
| `.ide-statusbar-item` | 20px | 11px |
| `.category-label` | 32px | 11px |
| `.ide-sidebar-search input` | 22px | 12px |

Also update category label colors:
- `.category-label.static`: `#89b4fa` → `#60a5fa`
- `.category-label.dynamic`: `#fab387` → `#fb923c`
- `.category-label.coop`: `#a6e3a1` → `#4ade80`
- `.category-label.noncoop`: `#f38ba8` → `#f472b6`

And their background opacities remain the same pattern with the new colors.

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/SourceCodePage.css
git commit -m "refactor(ui): unify SourceCodePage with global theme, 14px code font"
```

---

### Task 6: Fix Inline Font Sizes in CapabilityPage.tsx

**Files:**
- Modify: `frontend/src/pages/CapabilityPage.tsx`

- [ ] **Step 1: Apply inline fontSize replacements**

| Line(s) | Old | New | Context |
|---------|-----|-----|---------|
| 268 | `style={{ color: '#ff5252' }}` | `style={{ color: 'var(--color-danger)' }}` | DeleteOutlined |
| 272 | `style={{ fontSize: 20, color: '#00d4ff' }}` | `style={{ fontSize: 16, color: 'var(--text-accent)' }}` | FileTextOutlined avatar |
| 276 | `style={{ fontSize: 24 }}` | Remove `style` entirely | Text description |
| 277 | `style={{ fontSize: 22 }}` | `style={{ fontSize: 12 }}` | Date text |
| 258 | `'rgba(0, 212, 255, 0.08)'` | `'rgba(94, 181, 204, 0.08)'` | Selected bg |
| 318 | `style={{ color: '#ff5252', fontSize: 22, ... }}` | `style={{ color: 'var(--color-danger)', fontSize: 13, ... }}` | Red tactics label |
| 321 | `style={{ fontSize: 26, padding: '4px 10px' }}` | `style={{ fontSize: 12, padding: '2px 8px' }}` | Red tactic tags |
| 330 | `style={{ color: '#40c4ff', fontSize: 22, ... }}` | `style={{ color: 'var(--color-info)', fontSize: 13, ... }}` | Blue tactics label |
| 335 | `style={{ fontSize: 26, padding: '4px 10px' }}` | `style={{ fontSize: 12, padding: '2px 8px' }}` | Blue tactic tags |
| 383 | `background: '#0d1b2a'` | `background: '#151a28'` | Kill chain card bg |
| 393 | `style={{ fontSize: 24, fontWeight: 600, margin: 0 }}` | `style={{ fontSize: 12, fontWeight: 600, margin: 0 }}` | Phase tag in summary |
| 402 | `style={{ fontSize: 22 }}` | `style={{ fontSize: 12 }}` | "暂无" text |
| 408 | `style={{ fontSize: 20, margin: 0 }}` | `style={{ fontSize: 11, margin: 0 }}` | Summary red tactic tags |
| 415 | `style={{ fontSize: 20, margin: 0 }}` | `style={{ fontSize: 11, margin: 0 }}` | Summary blue tactic tags |
| 451 | `style={{ color: phase.color, fontSize: 22, ... }}` | `style={{ color: phase.color, fontSize: 13, ... }}` | Phase label in form |
| 368 | `'rgba(0,212,255,0.3), rgba(0,212,255,0.6)'` | `'rgba(94,181,204,0.3), rgba(94,181,204,0.6)'` | Arrow gradient |
| 375 | `borderLeft: '6px solid rgba(0,212,255,0.6)'` | `borderLeft: '6px solid rgba(94,181,204,0.6)'` | Arrow tip |

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/CapabilityPage.tsx
git commit -m "refactor(ui): fix CapabilityPage inline font sizes and colors"
```

---

### Task 7: Fix Inline Font Sizes in ScenarioPage.tsx

**Files:**
- Modify: `frontend/src/pages/ScenarioPage.tsx`

- [ ] **Step 1: Apply inline fontSize replacements**

| Line(s) | Old | New | Context |
|---------|-----|-----|---------|
| 296 | `fontSize: 32` | `fontSize: 16` | Phase emoji icon |
| 297 | `fontSize: 26, whiteSpace: 'nowrap'` | `fontSize: 14, whiteSpace: 'nowrap'` | Phase label in table |
| 322, 346, 370, 394 | `style={{ fontSize: 24 }}` | Remove `style` entirely | "—" dash fallback text |
| 424 | `style={{ fontSize: 24 }}` | Remove `style` entirely | Algorithm tag text |
| 439 | `fontSize: 32` | `fontSize: 16` | Phase emoji in force table |
| 441 | `fontSize: 26` | `fontSize: 14` | Phase label in force table |
| 450, 463 | `style={{ fontSize: 24 }}` | Remove `style` entirely | "暂无" text |
| 453 | `style={{ fontSize: 24 }}` | `style={{ fontSize: 12 }}` | Red tactic tags |
| 466 | `style={{ fontSize: 24 }}` | `style={{ fontSize: 12 }}` | Blue tactic tags |
| 523 | `'rgba(0, 212, 255, 0.08)'` | `'rgba(94, 181, 204, 0.08)'` | Selected bg |
| 533, 540 | `style={{ color: '#ff5252' }}` | `style={{ color: 'var(--color-danger)' }}` | Delete icon |
| 539 | `style={{ fontSize: 18, color: '#00d4ff' }}` | `style={{ fontSize: 14, color: 'var(--text-accent)' }}` | ExperimentOutlined |
| 540 | `style={{ fontSize: 26 }}` | Remove `style` entirely | Scenario name text |
| 542 | `style={{ fontSize: 22 }}` | `style={{ fontSize: 12 }}` | Scenario description text |

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/ScenarioPage.tsx
git commit -m "refactor(ui): fix ScenarioPage inline font sizes and colors"
```

---

### Task 8: Fix Inline Font Sizes in TacticsPage.tsx

**Files:**
- Modify: `frontend/src/pages/TacticsPage.tsx`

- [ ] **Step 1: Apply inline fontSize replacements**

| Line(s) | Old | New | Context |
|---------|-----|-----|---------|
| 263 | `style={{ fontSize: 24 }}` (Text "红方↓ / 蓝方→") | `style={{ fontSize: 13 }}` | Matrix header |
| 271 | `style={{ fontSize: 24 }}` (Text in row label) | `style={{ fontSize: 13 }}` | Red tactic name in matrix |
| 274 | `style={{ color: '#ff5252', cursor: 'pointer', fontSize: 22 }}` | `style={{ color: 'var(--color-danger)', cursor: 'pointer', fontSize: 14 }}` | Remove row icon |
| 284 | `style={{ fontSize: 22 }}` (blue tactic column header) | `style={{ fontSize: 12 }}` | Column header |
| 287 | `style={{ color: '#ff5252', cursor: 'pointer', fontSize: 20 }}` | `style={{ color: 'var(--color-danger)', cursor: 'pointer', fontSize: 12 }}` | Remove col icon |
| 362 | `'rgba(0, 212, 255, 0.08)'` | `'rgba(94, 181, 204, 0.08)'` | Selected bg |
| 371 | `style={{ color: '#ff5252' }}` | `style={{ color: 'var(--color-danger)' }}` | Delete icon |
| 375 | `style={{ fontSize: 26 }}` | Remove `style` entirely | Library name text |
| 379 | `style={{ fontSize: 22 }}` | `style={{ fontSize: 12 }}` | Matrix dimension text |
| 474 | `style={{ fontSize: 24 }}` (version history date) | `style={{ fontSize: 12 }}` | Version date |

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/TacticsPage.tsx
git commit -m "refactor(ui): fix TacticsPage inline font sizes and colors"
```

---

### Task 9: Fix Inline Font Sizes in SolvePage.tsx

**Files:**
- Modify: `frontend/src/pages/SolvePage.tsx`

- [ ] **Step 1: Apply inline fontSize replacements**

| Line(s) | Old | New | Context |
|---------|-----|-----|---------|
| 168 | `style={{ fontSize: 24 }}` | `style={{ fontSize: 13 }}` | "收益矩阵" text |
| 179 | `style={{ fontSize: 22 }}` | `style={{ fontSize: 12 }}` | Red tactic in matrix |
| 181 | `style={{ fontSize: 20 }}` | `style={{ fontSize: 11 }}` | Blue tactic header |
| 188 | `fontSize: 22` | `fontSize: 12` | Matrix cell value |
| 188 | `color: '#00e676'` | `color: '#4ade80'` | Green cell |
| 188 | `color: '#ffab40'` | `color: '#fbbf24'` | Orange cell |
| 188 | `color: '#ff5252'` | `color: '#f87171'` | Red cell |
| 202 | `style={{ fontSize: 26 }}` | `style={{ fontSize: 14 }}` | "策略推荐" text |
| 223, 244 | `style={{ fontSize: 22 }}` | `style={{ fontSize: 12 }}` | Strategy/payoff text |
| 233 | `style={{ fontSize: 20 }}` | `style={{ fontSize: 11 }}` | Payoff tags |
| 280 | `style={{ color: phaseColor(p), fontSize: 24 }}` | `style={{ color: phaseColor(p), fontSize: 13 }}` | Network step title |
| 286 | `fontSize: 32` | `fontSize: 16` | Statistic value |
| 312 | `fontSize: 32` | `fontSize: 16` | Chain probability statistic |
| 332 | `style={{ fontSize: 20 }}` | `style={{ fontSize: 11 }}` | Kill chain path tags |
| 388 | `style={{ backgroundColor: '#00d4ff' }}` | `style={{ backgroundColor: '#5EB5CC' }}` | Iteration badge |
| 389 | `style={{ fontSize: 24 }}` | `style={{ fontSize: 12 }}` | Iteration date |
| 393 | `style={{ fontSize: 22, color: '#ffab40' }}` | `style={{ fontSize: 12, color: '#fbbf24' }}` | Best chain probability |
| 412 | `style={{ fontSize: 20 }}` | `style={{ fontSize: 11 }}` | Iteration path tags |

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/SolvePage.tsx
git commit -m "refactor(ui): fix SolvePage inline font sizes and colors"
```

---

### Task 10: Fix Inline Font Sizes in CptPage.tsx

**Files:**
- Modify: `frontend/src/pages/CptPage.tsx`

- [ ] **Step 1: Apply inline fontSize replacements**

| Line(s) | Old | New | Context |
|---------|-----|-----|---------|
| 427 | `style={{ fontSize: 20 }}` | `style={{ fontSize: 12 }}` | Version history date |

No other inline fontSize overrides in this file — the CSS handles the rest.

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/CptPage.tsx
git commit -m "refactor(ui): fix CptPage inline font size"
```

---

### Task 11: Fix Inline Font Sizes in SourceCodePage.tsx

**Files:**
- Modify: `frontend/src/pages/SourceCodePage.tsx`

- [ ] **Step 1: Apply inline replacements**

| Line(s) | Old | New | Context |
|---------|-----|-----|---------|
| 269 | `style={{ color: '#a6e3a1' }}` | `style={{ color: 'var(--color-success)' }}` | Python icon color |
| 304 | `style={{ fontSize: 22, color: '#585b70' }}` | `style={{ fontSize: 11, color: 'var(--text-muted)' }}` | Total files count |

- [ ] **Step 2: Commit**

```bash
git add frontend/src/pages/SourceCodePage.tsx
git commit -m "refactor(ui): fix SourceCodePage inline colors"
```

---

### Task 12: Build Verification

**Files:** None (verification only)

- [ ] **Step 1: Run TypeScript type check**

Run: `cd frontend && npx tsc --noEmit`
Expected: PASS with no errors

- [ ] **Step 2: Run Vite build**

Run: `cd frontend && npx vite build`
Expected: Build completes without errors

- [ ] **Step 3: Visual smoke test**

Run: `cd frontend && npx vite --port 3000`
Open http://localhost:3000 and verify:
- Header is 44px tall, no glow
- Sidebar shows all 6 items at 14px, collapses to 64px icons-only
- All page content is 14px, not 24px
- Kill chain phase colors are visible but less saturated
- CPT matrix cells are 80×36px, text 13px
- Source code page matches global color scheme

- [ ] **Step 4: Final commit**

```bash
git add -A
git commit -m "refactor(ui): human factors optimization complete — 14px base, soft palette, collapsible sidebar"
```
