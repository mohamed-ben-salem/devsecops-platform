import { useCallback, useEffect, useMemo, useState } from 'react';
import { App as AntApp, Button, Layout, Space, Tag, Typography } from 'antd';
import { BellOutlined, PlusOutlined, ReloadOutlined, ShopOutlined } from '@ant-design/icons';
import { motion } from 'motion/react';
import { createOrder, fetchOrders, searchOrders } from './api.js';
import { fadeUp, stagger } from './motion.js';
import OverviewCards from './components/OverviewCards.jsx';
import OrderTable from './components/OrderTable.jsx';
import StatusPanel from './components/StatusPanel.jsx';
import NewOrderModal from './components/NewOrderModal.jsx';
import OrderDrawer from './components/OrderDrawer.jsx';

const { Header, Content, Footer } = Layout;
const { Title, Text } = Typography;

export default function App() {
  const { message } = AntApp.useApp();
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [selectedOrder, setSelectedOrder] = useState(null);

  const loadOrders = useCallback(async (searchTerm = '') => {
    setLoading(true);
    try {
      const data = searchTerm.trim() ? await searchOrders(searchTerm.trim()) : await fetchOrders();
      setOrders(Array.isArray(data) ? data : []);
    } catch (error) {
      message.error(error.message || 'Unable to load orders');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    loadOrders();
  }, [loadOrders]);

  const visibleOrders = useMemo(() => {
    if (statusFilter === 'all') return orders;
    return orders.filter((order) => order.status === statusFilter);
  }, [orders, statusFilter]);

  const handleSearch = (value) => {
    setQuery(value);
    loadOrders(value);
  };

  const handleCreate = async (values) => {
    setCreating(true);
    try {
      const created = await createOrder(values);
      setCreateOpen(false);
      message.success(
        created?.status === 'paid'
          ? `Order #${created.id} created and charged`
          : `Order #${created.id} created as pending`
      );
      await loadOrders(query);
      return true;
    } catch (error) {
      message.error(error.message || 'Unable to create order');
      return false;
    } finally {
      setCreating(false);
    }
  };

  return (
    <Layout style={{ minHeight: '100vh', background: 'transparent' }}>
      <Header className="app-header">
        <div className="header-inner">
          <Space size={12} align="center">
            <motion.span
              className="brand-mark"
              initial={{ scale: 0.7, rotate: -12, opacity: 0 }}
              animate={{ scale: 1, rotate: 0, opacity: 1 }}
              transition={{ type: 'spring', stiffness: 260, damping: 18, delay: 0.1 }}
              whileHover={{ rotate: 8, scale: 1.06 }}
            >
              <ShopOutlined />
            </motion.span>
            <div className="brand-copy">
              <Text strong className="brand-name">Souk Tounes</Text>
              <Text className="brand-subtitle">Order operations</Text>
            </div>
            <Tag className="sandbox-tag" bordered={false}>Tunisie</Tag>
          </Space>
          <div className="header-actions">
            <span className="system-state"><span className="state-dot" />All systems operational</span>
            <Button type="text" shape="circle" icon={<BellOutlined />} aria-label="Notifications" />
          </div>
        </div>
      </Header>
      <Content>
        <motion.div className="page-shell" variants={stagger} initial="hidden" animate="show">
          <motion.div className="hero-row" variants={fadeUp}>
            <div>
              <Text className="eyebrow">Overview</Text>
              <Title level={2} className="page-title">Order operations</Title>
              <Text className="page-subtitle">Track orders, payments and customer activity across Tunisia from one calm workspace.</Text>
            </div>
            <Space wrap>
              <Button icon={<ReloadOutlined />} onClick={() => loadOrders(query)} loading={loading}>Refresh</Button>
              <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>New order</Button>
            </Space>
          </motion.div>
          <OverviewCards orders={orders} />
          <div className="content-grid">
            <OrderTable
              orders={visibleOrders}
              loading={loading}
              query={query}
              statusFilter={statusFilter}
              onStatusChange={setStatusFilter}
              onSearch={handleSearch}
              onView={setSelectedOrder}
            />
            <StatusPanel orders={orders} onView={setSelectedOrder} />
          </div>
        </motion.div>
      </Content>
      <Footer className="app-footer">Souk Tounes · sandbox demonstrator for the PDS-015 DevSecOps platform</Footer>
      <NewOrderModal
        open={createOpen}
        loading={creating}
        onCancel={() => setCreateOpen(false)}
        onSubmit={handleCreate}
      />
      <OrderDrawer order={selectedOrder} onClose={() => setSelectedOrder(null)} />
    </Layout>
  );
}
