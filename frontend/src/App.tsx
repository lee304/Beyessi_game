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
