import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const { VITE_VIDEO_OBSERVATION_DEV_AGENT_PORT } = loadEnv(mode, process.cwd(), 'VITE_VIDEO_OBSERVATION_')
  const observationPort = Number(VITE_VIDEO_OBSERVATION_DEV_AGENT_PORT)
  const observationProxy = Number.isInteger(observationPort) && observationPort > 0 && observationPort <= 65535
    ? {
      '/api/video-observation-agent': {
        target: `http://127.0.0.1:${observationPort}`,
        rewrite: (path: string) => path.replace(/^\/api\/video-observation-agent/, '')
      }
    }
    : {}

  return {
    plugins: [vue()],
    // @novnc/novnc 使用了 top-level await，需要 esnext target 才能构建。
    build: { target: 'esnext' },
    optimizeDeps: { esbuildOptions: { target: 'esnext' } },
    server: {
      proxy: {
        ...observationProxy,
        // 将 /api/agent 开头的请求代理到 FastAPI Agent 服务（开发环境）
        '/api/agent': {
          target: 'http://localhost:8010',
          changeOrigin: true,
          rewrite: path => path.replace(/^\/api\/agent/, '')
        },
        // Docker API 代理：operation 操作环境路由（start/stop/status/vnc 桥接）
        // 由 ai-agent-service（8010）提供，ws:true 支持 noVNC WebSocket 桥接。
        '/api/docker': {
          target: 'http://localhost:8010',
          changeOrigin: true,
          ws: true,
        }
      }
    }
  }
})
