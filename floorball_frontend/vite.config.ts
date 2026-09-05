import { defineApplicationConfig } from '@vben/vite-config';

export default defineApplicationConfig({
  overrides: {
    optimizeDeps: {
      include: [
        'echarts/core',
        'echarts/charts',
        'echarts/components',
        'echarts/renderers',
        'qrcode',
        '@iconify/iconify',
        'ant-design-vue/es/locale/zh_CN',
        'ant-design-vue/es/locale/en_US',
      ],
    },
    server: {
      proxy: {
        '/basic-api': {
          target: 'http://127.0.0.1:8001',
          changeOrigin: true,
          ws: true,
          rewrite: (path) => path.replace(/^\/basic-api/, ''),
        },
        '/api': {
          target: 'http://127.0.0.1:8001',
          changeOrigin: true,
          ws: true,
        },
        // 人工配对页的 Track 截图、热图和轨迹图由 FastAPI 的 /results
        // 静态目录提供；开发环境也必须转发，不能请求 Vite 自身的 5173 端口。
        '/results': {
          target: 'http://127.0.0.1:8001',
          changeOrigin: true,
        },
      },
      open: true, // 项目启动后，自动打开
      warmup: {
        clientFiles: ['./index.html', './src/{views,components}/*'],
      },
    },
  },
});
