<template>
  <v-container style="max-width: 560px">
    <h2 class="text-h6 mb-4">Mi cuenta</h2>
    <v-card class="pa-4 mb-4">
      <div class="text-caption text-medium-emphasis mb-1">Email (no se puede cambiar)</div>
      <div class="text-body-1 font-weight-medium mb-3">{{ customer.profile?.email || '—' }}</div>
      <div class="text-caption text-medium-emphasis mb-1">Apellido y nombre (no se puede cambiar)</div>
      <div class="text-body-1 font-weight-medium mb-3">{{ customer.profile?.name || '—' }}</div>
      <v-text-field v-model="phone" label="Nº teléfono *" density="compact" :error-messages="phoneErr" prefix="+54" class="mb-2" type="tel" />
      <v-text-field v-model="address" label="Dirección *" density="compact" :error-messages="addressErr" hint="Calle y altura. Se usa por defecto en tus pedidos." persistent-hint class="mb-2" />
      <div class="d-flex ga-2 align-start mb-2">
        <v-text-field v-model="city" label="Ciudad *" density="compact" :error-messages="cityErr" hint="Mejora la precisión del mapa" persistent-hint class="flex-grow-1" />
        <v-text-field v-model="postal" label="Código postal" density="compact" style="max-width:150px" />
      </div>
      <div class="d-flex align-center ga-2 mb-2">
        <v-btn size="small" variant="tonal" prepend-icon="mdi-map-marker-check" @click="mapDialog = true">
          Ubicar en mapa
        </v-btn>
        <v-chip v-if="addressGeo" size="small" color="success" variant="tonal">
          <v-icon icon="mdi-check" start />Ubicación guardada
        </v-chip>
      </div>
      <v-alert v-if="okMsg" type="success" variant="tonal" density="compact" class="mb-2">{{ okMsg }}</v-alert>
      <v-alert v-if="errorMsg" type="error" variant="tonal" density="compact" class="mb-2">{{ errorMsg }}</v-alert>
      <v-btn color="primary" block :loading="saving" @click="askConfirm">Guardar cambios</v-btn>
      <v-btn variant="text" block class="mt-2" @click="goCatalog">Volver al catálogo</v-btn>
    </v-card>
    <v-dialog v-model="confirmDlg" max-width="440">
      <v-card>
        <v-card-title>Actualizar teléfono y dirección de entrega</v-card-title>
        <v-card-text>
          <div class="text-body-2 mb-2">
            Desde acá podés actualizar tu teléfono y la dirección de entrega de tus pedidos.
          </div>
          <div class="text-body-2">Teléfono: <strong>{{ phone }}</strong></div>
          <div class="text-body-2">Dirección: <strong>{{ address }}</strong></div>
          <div class="text-caption text-medium-emphasis mt-2">
            Los cambios quedan registrados en tu cuenta y se usarán por defecto en tus próximos pedidos.
          </div>
          <v-alert v-if="errorMsg" type="error" variant="tonal" density="compact" class="mt-2">{{ errorMsg }}</v-alert>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" @click="confirmDlg = false">Cancelar</v-btn>
          <v-btn color="primary" :loading="saving" @click="save">Confirmar</v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
    <v-dialog v-model="mapDialog" max-width="640" scrollable>
      <v-card>
        <v-card-title class="text-subtitle-1">Ubicá tu dirección en el mapa</v-card-title>
        <v-card-text>
          <AddressMapPicker
            :lat="addressGeo?.lat ?? null"
            :lng="addressGeo?.lng ?? null"
            :address-hint="[address, city].filter(Boolean).join(', ')"
            @confirm="onMapConfirm"
            @cancel="mapDialog = false"
          />
        </v-card-text>
      </v-card>
    </v-dialog>
    <MyOrders />
  </v-container>
</template>
<script setup lang="ts">
import { ref, computed, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { parsePhoneNumberFromString } from 'libphonenumber-js'
import { useCustomerStore } from '@/stores/customer.store'
import MyOrders from '@/components/MyOrders.vue'
import AddressMapPicker, { type MapAddress } from '@/components/AddressMapPicker.vue'

const route = useRoute()
const router = useRouter()
const customer = useCustomerStore()
const slug = computed(() => (route.params.slug as string) || 'ice-zone')

const phone = ref('')
const address = ref('')
const city = ref('')
const postal = ref('')
const saving = ref(false)
const okMsg = ref<string | null>(null)
const errorMsg = ref<string | null>(null)
const confirmDlg = ref(false)
const mapDialog = ref(false)
const addressGeo = ref<MapAddress | null>(null)
const phoneErr = ref('')
const addressErr = ref('')
const cityErr = ref('')

function nationalWithoutTrunk(national: string): string {
  return national.replace(/^0/, '').replace(/(\s)15(\s|-)/, '$1')
}

function fillFromProfile() {
  const raw = customer.profile?.phone || ''
  try {
    const parsed = parsePhoneNumberFromString(raw, 'AR')
    phone.value = parsed ? nationalWithoutTrunk(parsed.formatNational()) : raw.replace(/^\+54\s?9?/, '')
  } catch {
    phone.value = raw
  }
  address.value = customer.profile?.default_address || ''
  city.value = customer.profile?.city || ''
  postal.value = customer.profile?.postal_code || ''
  const lat = customer.profile?.address_lat
  const lng = customer.profile?.address_lng
  addressGeo.value =
    typeof lat === 'number' && typeof lng === 'number'
      ? { lat, lng, display_name: address.value, city: city.value, postal_code: postal.value }
      : null
}

onMounted(async () => {
  customer.hydrate(slug.value)
  if (!customer.isAuthenticated) {
    router.push(`/${slug.value}/login`)
    return
  }
  await customer.fetchMe(slug.value)
  fillFromProfile()
})
watch(() => customer.profile, fillFromProfile)
watch(address, (v) => {
  // Manual edits after a map confirmation invalidate the pinned location.
  if (addressGeo.value && v !== addressGeo.value.display_name) addressGeo.value = null
})

function onMapConfirm(value: MapAddress): void {
  address.value = value.display_name
  addressGeo.value = value
  addressErr.value = ''
  if (value.city) city.value = value.city
  if (value.postal_code) postal.value = value.postal_code
  cityErr.value = ''
  mapDialog.value = false
}

function goCatalog() {
  router.push(`/${slug.value}`)
}
function askConfirm() {
  okMsg.value = null
  errorMsg.value = null
  phoneErr.value = ''
  addressErr.value = ''
  cityErr.value = ''
  const parsed = parsePhoneNumberFromString(phone.value.trim(), 'AR')
  if (!parsed || !parsed.isValid()) {
    phoneErr.value = 'Teléfono inválido. Sin 0 ni 15.'
    return
  }
  if (!address.value.trim() || !/\d/.test(address.value)) {
    addressErr.value = 'Incluí altura/número. Ej: San Martín 1234'
    return
  }
  if (!city.value.trim()) {
    cityErr.value = 'Requerido'
    return
  }
  confirmDlg.value = true
}

async function save() {
  errorMsg.value = null
  saving.value = true
  try {
    // Name and email are identity fields: they keep their registered value.
    await customer.updateProfile(slug.value, {
      name: customer.profile?.name || '',
      phone: parsePhoneNumberFromString(phone.value.trim(), 'AR')!.format('E.164'),
      default_address: address.value.trim(),
      city: city.value.trim(),
      postal_code: postal.value.trim(),
      address_lat: addressGeo.value?.lat ?? null,
      address_lng: addressGeo.value?.lng ?? null,
    })
    confirmDlg.value = false
    okMsg.value = 'Datos actualizados'
  } catch (e: unknown) {
    const resp = (e as { response?: { status?: number; data?: { error?: { message?: string } } } })?.response
    errorMsg.value = resp?.data?.error?.message || 'No se pudo guardar'
  } finally {
    saving.value = false
  }
}
</script>
