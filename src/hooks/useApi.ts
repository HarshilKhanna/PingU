import useSWR from 'swr';
import { api } from '@/lib/api';

const fetcher = (url: string) => api.get(url);

export function useMonitors() {
  const { data, error, isLoading, mutate } = useSWR('/monitors', fetcher, {
    refreshInterval: 10000
  });
  return {
    monitors: data,
    isLoading,
    isError: error,
    mutate
  };
}

export function useMonitor(id: string) {
  const { data, error, isLoading, mutate } = useSWR(id ? `/monitors/${id}` : null, fetcher, {
    refreshInterval: 10000
  });
  return {
    monitor: data,
    isLoading,
    isError: error,
    mutate
  };
}

export function useMonitorMetrics(id: string, range: string = '24h') {
  const { data, error, isLoading } = useSWR(id ? `/monitors/${id}/metrics?range=${range}` : null, fetcher, {
    refreshInterval: 10000
  });
  return {
    metrics: data?.data,
    isLoading,
    isError: error
  };
}

export function useMonitorUptime(id: string) {
  const { data, error, isLoading } = useSWR(id ? `/monitors/${id}/uptime` : null, fetcher, {
    refreshInterval: 10000
  });
  return {
    uptime: data,
    isLoading,
    isError: error
  };
}

export function useDashboardSummary() {
  const { data, error, isLoading } = useSWR('/dashboard/summary', fetcher, {
    refreshInterval: 10000 // Refresh every 10s
  });
  return {
    summary: data,
    isLoading,
    isError: error
  };
}

export function useIncidents() {
  const { data, error, isLoading, mutate } = useSWR('/incidents', fetcher, {
    refreshInterval: 10000 // Refresh every 10s
  });
  return {
    incidents: data,
    isLoading,
    isError: error,
    mutate
  };
}

export function useCurrentUser() {
  const { data, error, isLoading, mutate } = useSWR('/auth/me', fetcher);
  return {
    user: data,
    isLoading,
    isError: error,
    mutate
  };
}

export function useAnalytics(range: string = '24h') {
  const { data, error, isLoading } = useSWR(`/analytics?range=${range}`, fetcher, {
    refreshInterval: 30000 // Refresh every 30s
  });
  return {
    analytics: data,
    isLoading,
    isError: error
  };
}

export function useBillingStatus() {
  const { data, error, isLoading, mutate } = useSWR('/billing/status', fetcher);
  return {
    billing: data,
    isLoading,
    isError: error,
    mutate
  };
}

export function useBillingPlans() {
  const { data, error, isLoading } = useSWR('/billing/plans', fetcher);
  return {
    plans: data,
    isLoading,
    isError: error
  };
}
