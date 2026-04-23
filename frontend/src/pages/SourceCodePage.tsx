import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import { message } from 'antd'
import { sourceApi } from '@/services/api'
import './SourceCodePage.css'

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

interface FileTreeNode {
  name: string
  path: string
  type: 'file' | 'directory'
  children?: FileTreeNode[]
  size?: number
}

/* ------------------------------------------------------------------ */
/*  Category display names                                             */
/* ------------------------------------------------------------------ */

const CATEGORY_LABELS: Record<string, string> = {
  c1_static_noncoop_complete:   '静态·非合作·完全信息',
  c2_static_noncoop_incomplete: '静态·非合作·不完全信息',
  c3_static_coop_complete:      '静态·合作·完全信息',
  c4_static_coop_incomplete:    '静态·合作·不完全信息',
  c5_dynamic_noncoop_complete:  '动态·非合作·完全信息',
  c6_dynamic_noncoop_incomplete:'动态·非合作·不完全信息',
  c7_dynamic_coop_complete:     '动态·合作·完全信息',
  c8_dynamic_coop_incomplete:   '动态·合作·不完全信息',
}

const categoryDisplayName = (dirName: string) => CATEGORY_LABELS[dirName] ?? dirName

const countFiles = (nodes: FileTreeNode[]): number =>
  nodes.reduce((sum, n) => sum + (n.type === 'file' ? 1 : countFiles(n.children ?? [])), 0)

/* ------------------------------------------------------------------ */
/*  Tree Item Component                                                */
/* ------------------------------------------------------------------ */

interface TreeItemProps {
  node: FileTreeNode
  depth: number
  selectedPath: string
  expandedDirs: Set<string>
  onToggleDir: (path: string) => void
  onSelectFile: (path: string) => void
  searchTerm: string
}

const TreeItem: React.FC<TreeItemProps> = React.memo(({
  node, depth, selectedPath, expandedDirs, onToggleDir, onSelectFile, searchTerm,
}) => {
  const isDir = node.type === 'directory'
  const isExpanded = expandedDirs.has(node.path)
  const isSelected = node.path === selectedPath
  const isInit = node.name === '__init__.py'
  const isPy = node.name.endsWith('.py') && !isInit

  // Filter by search
  if (searchTerm) {
    if (isDir) {
      const hasMatch = (n: FileTreeNode): boolean =>
        n.name.toLowerCase().includes(searchTerm) ||
        (n.children?.some(hasMatch) ?? false)
      if (!hasMatch(node)) return null
    } else {
      if (!node.name.toLowerCase().includes(searchTerm)) return null
    }
  }

  const handleClick = () => {
    if (isDir) {
      onToggleDir(node.path)
    } else if (node.name.endsWith('.py')) {
      onSelectFile(node.path)
    }
  }

  const fileCount = isDir ? countFiles(node.children ?? []) : 0
  const isCategory = depth === 0 && isDir

  return (
    <>
      <div
        className={`tree-item${isSelected ? ' selected' : ''}`}
        style={{ paddingLeft: 8 + depth * 16 }}
        onClick={handleClick}
        title={node.path}
      >
        {isDir ? (
          <span className={`tree-chevron${isExpanded ? ' expanded' : ''}`}>&#9654;</span>
        ) : (
          <span className="tree-chevron spacer" />
        )}
        <span className={`tree-icon${isDir ? (isExpanded ? ' folder open' : ' folder') : (isPy ? ' file-py' : ' file-init')}`}>
          {isDir ? (isExpanded ? '📂' : '📁') : (isPy ? '🐍' : '○')}
        </span>
        <span className={`tree-item-name${isDir ? ' directory' : ''}`}>
          {isCategory ? categoryDisplayName(node.name) : node.name}
        </span>
        {isDir && fileCount > 0 && (
          <span className="tree-item-badge">{fileCount}</span>
        )}
      </div>
      {isDir && isExpanded && node.children && (
        <div className="tree-children">
          {node.children.map(child => (
            <TreeItem
              key={child.path}
              node={child}
              depth={depth + 1}
              selectedPath={selectedPath}
              expandedDirs={expandedDirs}
              onToggleDir={onToggleDir}
              onSelectFile={onSelectFile}
              searchTerm={searchTerm}
            />
          ))}
        </div>
      )}
    </>
  )
})

TreeItem.displayName = 'TreeItem'

/* ------------------------------------------------------------------ */
/*  Main Component                                                     */
/* ------------------------------------------------------------------ */

const SourceCodePage: React.FC = () => {
  const [treeNodes, setTreeNodes] = useState<FileTreeNode[]>([])
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [selectedPath, setSelectedPath] = useState('')
  const [code, setCode] = useState('')
  const [originalCode, setOriginalCode] = useState('')
  const [expandedDirs, setExpandedDirs] = useState<Set<string>>(new Set())
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [searchTerm, setSearchTerm] = useState('')
  const [cursorLine, setCursorLine] = useState(1)

  const codeRef = useRef<HTMLTextAreaElement>(null)
  const gutterRef = useRef<HTMLDivElement>(null)
  const containerRef = useRef<HTMLDivElement>(null)

  // Sync scroll between gutter and code
  const handleScroll = useCallback(() => {
    if (gutterRef.current && containerRef.current) {
      gutterRef.current.style.transform = `translateY(-${containerRef.current.scrollTop}px)`
    }
  }, [])

  /* ---------- Load tree ---------- */
  const loadTree = useCallback(async () => {
    setLoading(true)
    try {
      const res = await sourceApi.tree()
      const nodes: FileTreeNode[] = Array.isArray(res.data) ? res.data : res.data.tree ?? []
      setTreeNodes(nodes)
      // Expand all top-level dirs by default
      const dirs = new Set<string>()
      nodes.forEach(n => { if (n.type === 'directory') dirs.add(n.path) })
      setExpandedDirs(dirs)
    } catch {
      message.error('加载文件树失败')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { loadTree() }, [loadTree])

  /* ---------- Select file ---------- */
  const handleSelectFile = useCallback(async (path: string) => {
    if (!path.endsWith('.py')) return
    setSelectedPath(path)
    setLoading(true)
    try {
      const res = await sourceApi.read(path)
      const content = typeof res.data === 'string' ? res.data : res.data.content ?? ''
      setCode(content)
      setOriginalCode(content)
      setCursorLine(1)
    } catch {
      message.error('读取文件失败')
    } finally {
      setLoading(false)
    }
  }, [])

  /* ---------- Toggle directory ---------- */
  const handleToggleDir = useCallback((path: string) => {
    setExpandedDirs(prev => {
      const next = new Set(prev)
      if (next.has(path)) next.delete(path)
      else next.add(path)
      return next
    })
  }, [])

  /* ---------- Save ---------- */
  const handleSave = useCallback(async () => {
    if (!selectedPath) return
    setSaving(true)
    try {
      await sourceApi.write(selectedPath, code)
      setOriginalCode(code)
      message.success('保存成功')
    } catch {
      message.error('保存失败')
    } finally {
      setSaving(false)
    }
  }, [selectedPath, code])

  /* ---------- Keyboard shortcut ---------- */
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 's') {
        e.preventDefault()
        if (code !== originalCode && selectedPath) handleSave()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [code, originalCode, selectedPath, handleSave])

  /* ---------- Derived ---------- */
  const isModified = code !== originalCode
  const lines = useMemo(() => code.split('\n'), [code])
  const lineCount = lines.length
  const fileName = selectedPath.split('/').pop() ?? ''
  const pathParts = selectedPath ? selectedPath.split('/') : []
  const totalFiles = useMemo(() => countFiles(treeNodes), [treeNodes])

  /* ---------- Track cursor line ---------- */
  const handleCodeClick = useCallback(() => {
    if (!codeRef.current) return
    const pos = codeRef.current.selectionStart
    const lineNum = code.slice(0, pos).split('\n').length
    setCursorLine(lineNum)
  }, [code])

  const handleCodeChange = useCallback((e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setCode(e.target.value)
    const pos = e.target.selectionStart
    setCursorLine(e.target.value.slice(0, pos).split('\n').length)
  }, [])

  const lowerSearch = searchTerm.toLowerCase()

  return (
    <div className="source-code-page">
      {/* ===== Tab Bar ===== */}
      <div className="ide-tab-bar">
        <button
          className="ide-action-btn"
          onClick={() => setSidebarCollapsed(c => !c)}
          title="切换侧边栏"
        >
          {sidebarCollapsed ? '☰' : '◧'}
        </button>

        {selectedPath ? (
          <button className="ide-tab active">
            <span style={{ color: 'var(--color-success)' }}>🐍</span>
            {fileName}
            {isModified && <span className="modified-dot" />}
          </button>
        ) : (
          <button className="ide-tab active">欢迎</button>
        )}

        <div className="ide-tab-bar-actions">
          <button
            className="ide-action-btn"
            onClick={loadTree}
            title="刷新文件树"
          >
            ↻
          </button>
          {selectedPath && (
            <button
              className="ide-action-btn save-btn"
              onClick={handleSave}
              disabled={!isModified || saving}
              title="保存 (Ctrl+S)"
            >
              {saving ? '...' : '💾'} 保存
            </button>
          )}
        </div>
      </div>

      {/* ===== Body ===== */}
      <div className="ide-body">
        {/* Sidebar */}
        <div className={`ide-sidebar${sidebarCollapsed ? ' collapsed' : ''}`}>
          <div className="ide-sidebar-header">
            <span className="ide-sidebar-title">算法源码</span>
            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{totalFiles} 个文件</span>
          </div>
          <div className="ide-sidebar-search">
            <input
              type="text"
              placeholder="搜索文件..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
            />
          </div>
          <div className="ide-sidebar-tree">
            {treeNodes.map(node => (
              <TreeItem
                key={node.path}
                node={node}
                depth={0}
                selectedPath={selectedPath}
                expandedDirs={expandedDirs}
                onToggleDir={handleToggleDir}
                onSelectFile={handleSelectFile}
                searchTerm={lowerSearch}
              />
            ))}
          </div>
        </div>

        {/* Editor */}
        <div className="ide-editor">
          {selectedPath ? (
            <>
              {/* Breadcrumb */}
              <div className="ide-breadcrumb">
                <span className="ide-breadcrumb-item">categories</span>
                {pathParts.map((part, i) => (
                  <React.Fragment key={i}>
                    <span className="ide-breadcrumb-sep">/</span>
                    <span className={`ide-breadcrumb-item${i === pathParts.length - 1 ? ' current' : ''}`}>
                      {i === 0 && CATEGORY_LABELS[part] ? categoryDisplayName(part) : part}
                    </span>
                  </React.Fragment>
                ))}
              </div>

              {/* Code area */}
              <div
                className="ide-code-container"
                ref={containerRef}
                onScroll={handleScroll}
              >
                {loading && (
                  <div className="ide-loading">
                    <div className="ide-spinner" />
                  </div>
                )}
                <div className="ide-gutter" ref={gutterRef}>
                  {lines.map((_, i) => (
                    <span
                      key={i}
                      className={`ide-line-number${cursorLine === i + 1 ? ' highlight' : ''}`}
                    >
                      {i + 1}
                    </span>
                  ))}
                </div>
                <textarea
                  ref={codeRef}
                  className="ide-code-content"
                  value={code}
                  onChange={handleCodeChange}
                  onClick={handleCodeClick}
                  onKeyUp={handleCodeClick}
                  spellCheck={false}
                  wrap="off"
                />
              </div>
            </>
          ) : (
            <div className="ide-welcome">
              {loading ? (
                <div className="ide-spinner" />
              ) : (
                <>
                  <div className="ide-welcome-icon">{'</>'}</div>
                  <div className="ide-welcome-title">博弈算法源码浏览器</div>
                  <div className="ide-welcome-hint">从左侧选择一个 .py 文件开始浏览</div>
                  <div className="ide-welcome-shortcuts">
                    <div className="ide-shortcut-row">
                      <span className="ide-shortcut-key">Ctrl+S</span>
                      <span>保存当前文件</span>
                    </div>
                    <div className="ide-shortcut-row">
                      <span className="ide-shortcut-key">☰</span>
                      <span>切换侧边栏</span>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </div>

      {/* ===== Status Bar ===== */}
      <div className="ide-statusbar">
        <span className="ide-statusbar-item accent">
          {selectedPath ? `📄 ${fileName}` : '博弈模型源码'}
        </span>
        {selectedPath && (
          <>
            <span className="ide-statusbar-item">行 {cursorLine}</span>
            <span className="ide-statusbar-item">共 {lineCount} 行</span>
            {isModified && (
              <span className="ide-statusbar-item" style={{ color: '#fab387' }}>● 已修改</span>
            )}
          </>
        )}
        <div className="ide-statusbar-right">
          <span className="ide-statusbar-item">Python</span>
          <span className="ide-statusbar-item">UTF-8</span>
          <span className="ide-statusbar-item">{totalFiles} 个算法</span>
        </div>
      </div>
    </div>
  )
}

export default SourceCodePage
