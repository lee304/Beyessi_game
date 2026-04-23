import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import { ConfigProvider, theme } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import App from './App'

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

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ConfigProvider locale={zhCN} theme={darkTheme}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </ConfigProvider>
  </React.StrictMode>
)
