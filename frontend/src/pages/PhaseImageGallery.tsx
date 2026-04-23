import { useState, useEffect, useCallback } from 'react'
import {
  Card, Upload, Image, Button, Space, Popconfirm, message, Empty,
} from 'antd'
import {
  PictureOutlined, UploadOutlined, DeleteOutlined,
} from '@ant-design/icons'
import type { UploadProps } from 'antd'
import { uploadApi } from '@/services/api'

interface UploadedImage {
  id: string
  scenario_id: string
  phase: string
  filename: string
  original_name: string
  size_bytes: number
  url: string
  created_at?: string
}

interface PhaseImageGalleryProps {
  scenarioId: string
  phase: string
}

const ACCEPT = '.png,.jpg,.jpeg,.gif,.bmp,.webp'
const MAX_SIZE = 10 * 1024 * 1024 // 10MB

function PhaseImageGallery({ scenarioId, phase }: PhaseImageGalleryProps) {
  const [images, setImages] = useState<UploadedImage[]>([])
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)

  const fetchImages = useCallback(async () => {
    setLoading(true)
    try {
      const res = await uploadApi.list(scenarioId, phase)
      setImages(res.data.images ?? [])
    } catch {
      // silently fail on load — empty gallery is fine
    } finally {
      setLoading(false)
    }
  }, [scenarioId, phase])

  useEffect(() => {
    fetchImages()
  }, [fetchImages])

  const handleUpload: UploadProps['customRequest'] = async (options) => {
    const file = options.file as File
    if (file.size > MAX_SIZE) {
      message.error(`文件 ${file.name} 超过 10MB 限制`)
      options.onError?.(new Error('文件过大'))
      return
    }

    setUploading(true)
    try {
      await uploadApi.upload(scenarioId, phase, [file])
      message.success(`${file.name} 上传成功`)
      options.onSuccess?.(null)
      fetchImages()
    } catch {
      message.error(`${file.name} 上传失败`)
      options.onError?.(new Error('上传失败'))
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (img: UploadedImage) => {
    try {
      await uploadApi.delete(img.id)
      message.success(`${img.original_name} 已删除`)
      setImages(prev => prev.filter(i => i.id !== img.id))
    } catch {
      message.error('删除失败')
    }
  }

  return (
    <Card
      size="small"
      type="inner"
      style={{ marginTop: 16, background: 'rgba(96,165,250,0.04)', borderColor: 'rgba(96,165,250,0.15)' }}
      title={
        <Space>
          <PictureOutlined style={{ color: '#60a5fa' }} />
          <span>附件图片</span>
          {images.length > 0 && (
            <span style={{ color: '#8a95a8', fontSize: 12, fontWeight: 400 }}>
              ({images.length})
            </span>
          )}
        </Space>
      }
      extra={
        <Upload
          accept={ACCEPT}
          showUploadList={false}
          customRequest={handleUpload}
          multiple
        >
          <Button
            icon={<UploadOutlined />}
            size="small"
            loading={uploading}
          >
            上传图片
          </Button>
        </Upload>
      }
      loading={loading}
    >
      {images.length === 0 ? (
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="暂无图片，点击右上角上传"
          style={{ margin: '8px 0' }}
        />
      ) : (
        <Image.PreviewGroup>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {images.map(img => (
              <div
                key={img.id}
                style={{
                  position: 'relative',
                  border: '1px solid var(--border-subtle, #303030)',
                  borderRadius: 6,
                  overflow: 'hidden',
                }}
              >
                <Image
                  src={img.url}
                  alt={img.original_name}
                  width={120}
                  height={90}
                  style={{ objectFit: 'cover', display: 'block' }}
                  placeholder
                />
                <div style={{
                  position: 'absolute', top: 2, right: 2, zIndex: 1,
                }}>
                  <Popconfirm
                    title="确定删除此图片？"
                    onConfirm={() => handleDelete(img)}
                    okText="删除"
                    cancelText="取消"
                  >
                    <Button
                      type="text"
                      size="small"
                      danger
                      icon={<DeleteOutlined />}
                      style={{
                        background: 'rgba(0,0,0,0.5)',
                        color: '#fff',
                        borderRadius: 4,
                        minWidth: 24,
                        height: 24,
                        padding: 0,
                      }}
                    />
                  </Popconfirm>
                </div>
                <div style={{
                  padding: '2px 4px',
                  fontSize: 10,
                  color: '#8a95a8',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  maxWidth: 120,
                }}>
                  {img.original_name}
                </div>
              </div>
            ))}
          </div>
        </Image.PreviewGroup>
      )}
    </Card>
  )
}

export default PhaseImageGallery
