export const themeConfig = {
  token: {
    colorPrimary: '#2f7d5c',
    colorInfo: '#2f7d5c',
    colorLink: '#2f7d5c',
    colorSuccess: '#2f7d5c',
    colorWarning: '#c27a1a',
    colorError: '#c24b3f',
    colorText: '#1f2933',
    colorTextSecondary: '#6b7280',
    colorBorder: '#e5e2da',
    colorBorderSecondary: '#efede7',
    colorBgLayout: '#f5f3ee',
    colorBgContainer: '#ffffff',
    colorFillAlter: '#faf9f5',
    borderRadius: 12,
    borderRadiusLG: 16,
    controlHeight: 40,
    fontFamily: '"Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif',
    boxShadowSecondary: '0 12px 32px rgba(31, 41, 51, 0.08)'
  },
  components: {
    Layout: {
      headerBg: 'rgba(255, 255, 255, 0.9)',
      bodyBg: '#f5f3ee',
      headerHeight: 72,
      headerPadding: '0 24px'
    },
    Card: {
      colorBorderSecondary: '#ece9e2'
    },
    Table: {
      headerBg: '#faf9f5',
      headerColor: '#667085',
      rowHoverBg: '#f8faf7',
      borderColor: '#f0eee8',
      cellPaddingBlock: 14
    },
    Button: {
      primaryShadow: 'none',
      defaultShadow: 'none',
      fontWeight: 600
    },
    Modal: {
      borderRadiusLG: 18
    },
    Segmented: {
      itemSelectedBg: '#ffffff',
      trackBg: '#efede7',
      itemSelectedColor: '#1f2933'
    },
    Input: {
      activeShadow: '0 0 0 3px rgba(47, 125, 92, 0.12)'
    },
    InputNumber: {
      activeShadow: '0 0 0 3px rgba(47, 125, 92, 0.12)'
    },
    Select: {
      activeOutlineColor: 'rgba(47, 125, 92, 0.12)'
    }
  }
};
