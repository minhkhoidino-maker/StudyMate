import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Model } from '../client'

export type WeekProgress = Model<'WeekProgress'>
export type TopicMastery = Model<'TopicMastery'>
export type CourseProgress = Model<'CourseProgress'>
export type CourseReadiness = Model<'CourseReadiness'>

/** Get week progress (PRG-01). */
export function useWeekProgress(start: string | null) {
  return useQuery({
    queryKey: ['progress', 'week', start],
    queryFn: () => api<WeekProgress>(start ? `/progress/week?start=${start}` : '/progress/week'),
  })
}

/** Get topic mastery (PRG-02). */
export function useTopicMastery() {
  return useQuery({
    queryKey: ['progress', 'topics'],
    queryFn: () => api<TopicMastery[]>('/progress/topics'),
  })
}

/** Get course progress (PRG-03). */
export function useCourseProgress() {
  return useQuery({
    queryKey: ['progress', 'courses'],
    queryFn: () => api<CourseProgress[]>('/progress/courses'),
  })
}

/** Exam readiness per course (PRG-05). */
export function useReadiness() {
  return useQuery({
    queryKey: ['progress', 'readiness'],
    queryFn: () => api<CourseReadiness[]>('/progress/readiness'),
  })
}

export type Wallet = Model<'Wallet'>
export type Shop = Model<'Shop'>
export type ShopItem = Model<'ShopItem'>
export type AttemptReward = Model<'AttemptReward'>

/** Coins, answer streak, owned items and the penguin's outfit (PRG-06, PRG-08). */
export function useWallet() {
  return useQuery({
    queryKey: ['progress', 'wallet'],
    queryFn: () => api<Wallet>('/progress/wallet'),
  })
}

/** The shop as it is today, with seasonal items (PRG-07, PRG-08). */
export function useShop() {
  return useQuery({
    queryKey: ['progress', 'shop'],
    queryFn: () => api<Shop>('/progress/shop'),
  })
}

function useWalletChanged() {
  const qc = useQueryClient()
  return (wallet: Wallet) => {
    qc.setQueryData(['progress', 'wallet'], wallet)
    qc.setQueryData<Shop>(['progress', 'shop'], (old) => (old ? { ...old, wallet } : old))
  }
}

/** Spend coins on a boost or a skin (PRG-07). */
export function useBuyItem() {
  const changed = useWalletChanged()
  return useMutation({
    mutationFn: (itemId: string) =>
      api<Wallet>('/progress/shop/buy', { method: 'POST', body: { item_id: itemId } }),
    onSuccess: changed,
  })
}

/** Choose what the penguin wears (PRG-08). */
export function useEquip() {
  const changed = useWalletChanged()
  return useMutation({
    mutationFn: (equipped: string[]) =>
      api<Wallet>('/progress/wallet/equipped', { method: 'PUT', body: { equipped } }),
    onSuccess: changed,
  })
}
