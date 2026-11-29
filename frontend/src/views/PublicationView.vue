<script setup>
    import { ref, computed, watch } from "vue";
    import { useRoute } from "vue-router";

    import AppPagination from "../components/AppPagination.vue";
    import FormField from "../components/FormField.vue";

    import { getPublication, getCopies, createCopy, updateCopy } from "../api/index.js";
    import { useAuthStore } from "../stores/auth.js";

    const route = useRoute();
    const auth = useAuthStore();

    const publication = ref(null);
    const copies = ref([]);
    const search = ref("");
    const available = ref("");
    const sort = ref("id:asc");
    const page = ref(1);
    const total = ref(0);
    const pageSize = 10;
    const totalPages = computed(() => Math.ceil(total.value / pageSize));
    const copiesLoading = ref(false);
    const copiesError = ref("");
    let copiesRequestId = 0;
    let publicationRequestId = 0;
    const errorMessage = ref("");
    const loading = ref(false);
    const showForm = ref(false);
    const editingCopy = ref(null);
    const inventoryNumber = ref("");
    const inventoryError = ref("");
    const successMessage = ref("");

    async function loadCopies(number = 1) {
        if (!auth.isLibrarian || !publication.value) {
            return;
        }
        const currentRequest = ++copiesRequestId;
        const [field, direction] = sort.value.split(":");
        copiesLoading.value = true;
        copiesError.value = "";
        try {
            const result = await getCopies(publication.value.id, {
                search: search.value,
                available: available.value,
                sort: field,
                direction,
                page: number,
                pageSize,
            });
            if (currentRequest === copiesRequestId) {
                copies.value = result.items;
                total.value = result.total;
                page.value = number;
            }
        } catch (error) {
            if (currentRequest === copiesRequestId) {
                copiesError.value = error.message;
            }
        } finally {
            if (currentRequest === copiesRequestId) {
                copiesLoading.value = false;
            }
        }
    }

    async function loadPublication() {
        const currentRequest = ++publicationRequestId;
        ++copiesRequestId;
        loading.value = true;
        errorMessage.value = "";
        publication.value = null;
        copies.value = [];
        total.value = 0;

        try {
            const result = await getPublication(Number(route.params.id));
            if (currentRequest === publicationRequestId) {
                publication.value = result;
                await loadCopies(1);
            }
        } catch (error) {
            if (currentRequest === publicationRequestId) {
                errorMessage.value = error.message;
            }
        } finally {
            if (currentRequest === publicationRequestId) {
                loading.value = false;
            }
        }
    }

    watch([search, available, sort], () => loadCopies(1));

    function openCopyForm(copy = null) {
        editingCopy.value = copy;
        inventoryNumber.value = copy?.inventory_number ?? "";
        inventoryError.value = "";
        successMessage.value = "";
        showForm.value = true;
    }
    function closeCopyForm() {
        showForm.value = false;
        editingCopy.value = null;
        inventoryNumber.value = "";
        inventoryError.value = "";
    }

    async function saveCopy() {
        inventoryError.value = "";

        const number = inventoryNumber.value.trim();

        if (!number) {
            inventoryError.value = "Введите инвентарный номер";
            return;
        }
        if (number.length > 50) {
            inventoryError.value = "Не более 50 символов";
            return;
        }
        try {
            if (editingCopy.value) {
                await updateCopy(editingCopy.value.id, number);
            } else {
                await createCopy(publication.value.id, number);
            }
        } catch (error) {
            inventoryError.value = error.message;
            return;
        }

        closeCopyForm();
        successMessage.value = "Экземпляр сохранен";

        await loadPublication();
    }

    watch(
        () => route.params.id,
        () => {
            closeCopyForm();
            search.value = "";
            available.value = "";
            sort.value = "id:asc";
            successMessage.value = "";
            loadPublication();
        },
        { immediate: true },
    );
</script>

<template>
    <h1 class="h3">Карточка издания</h1>

    <RouterLink to="/publications" class="d-inline-block mb-3"> Назад к каталогу </RouterLink>
    <div v-if="successMessage" class="alert alert-success">
        {{ successMessage }}
    </div>
    <div v-if="errorMessage" class="alert alert-danger">
        {{ errorMessage }}
    </div>

    <p v-else-if="loading" class="text-secondary">Загрузка...</p>

    <template v-else-if="publication">
        <div class="card p-3 mb-4">
            <h2 class="h4">{{ publication.title }}</h2>

            <p class="mb-1">{{ publication.author }}, {{ publication.publication_year }}</p>

            <p class="mb-1">Жанр: {{ publication.genre }}</p>
            <p class="mb-3">ISBN: {{ publication.isbn || "—" }}</p>

            <div class="d-flex flex-wrap gap-3">
                <span>
                    Всего экземпляров:
                    <strong>{{ publication.total_copies }}</strong>
                </span>

                <span>
                    Доступно:
                    <strong>{{ publication.available_copies }}</strong>
                </span>
            </div>
        </div>

        <section v-if="auth.isLibrarian">
            <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                <h2 class="h5 mb-0">Экземпляры</h2>

                <button type="button" class="btn btn-primary" @click="openCopyForm()">
                    Добавить экземпляр
                </button>
            </div>

            <div class="row g-3 mb-3">
                <div class="col-lg-5">
                    <label for="copy-search" class="form-label">Поиск</label>
                    <input
                        id="copy-search"
                        v-model="search"
                        type="search"
                        maxlength="50"
                        class="form-control"
                        placeholder="По инвентарному номеру"
                    />
                </div>
                <div class="col-sm-6 col-lg-3">
                    <label for="copy-available" class="form-label">Доступность</label>
                    <select id="copy-available" v-model="available" class="form-select">
                        <option value="">Все</option>
                        <option value="true">Доступные</option>
                        <option value="false">Выданные</option>
                    </select>
                </div>
                <div class="col-sm-6 col-lg-4">
                    <label for="copy-sort" class="form-label">Сортировка</label>
                    <select id="copy-sort" v-model="sort" class="form-select">
                        <option value="id:asc">По порядку добавления</option>
                        <option value="inventory_number:asc">По номеру (возрастание)</option>
                        <option value="inventory_number:desc">По номеру (убывание)</option>
                        <option value="available:desc">Сначала доступные</option>
                        <option value="available:asc">Сначала выданные</option>
                    </select>
                </div>
            </div>
            <div v-if="copiesError" class="alert alert-danger">{{ copiesError }}</div>
            <p v-else-if="copiesLoading" class="text-secondary">Загрузка...</p>
            <div v-else class="table-responsive">
                <table class="table table-bordered table-hover align-middle">
                    <thead class="table-light">
                        <tr>
                            <th>Инвентарный номер</th>
                            <th>Доступность</th>
                            <th>Действия</th>
                        </tr>
                    </thead>

                    <tbody>
                        <tr v-for="copy in copies" :key="copy.id">
                            <td>{{ copy.inventory_number }}</td>

                            <td :class="copy.available ? 'text-success' : 'text-secondary'">
                                {{ copy.available ? "Доступен" : "Выдан" }}
                            </td>
                            <td>
                                <button
                                    type="button"
                                    class="btn btn-link btn-sm p-0"
                                    @click="openCopyForm(copy)"
                                >
                                    Изменить
                                </button>
                            </td>
                        </tr>

                        <tr v-if="copies.length === 0">
                            <td colspan="3" class="text-center text-secondary py-3">
                                Экземпляры отсутствуют
                            </td>
                        </tr>
                    </tbody>
                </table>
            </div>
            <div
                v-if="!copiesLoading && !copiesError"
                class="d-flex flex-wrap justify-content-between align-items-center gap-2"
            >
                <span class="text-secondary">Всего: {{ total }}</span>
                <AppPagination :page="page" :total-pages="totalPages" @change="loadCopies" />
            </div>
            <div v-if="showForm" class="card p-3 mt-3">
                <h2 class="h5 mb-3">
                    {{ editingCopy ? "Редактирование экземпляра" : "Добавление экземпляра" }}
                </h2>

                <form novalidate @submit.prevent="saveCopy">
                    <div class="row">
                        <div class="col-md-6">
                            <FormField
                                id="inventory-number"
                                v-model="inventoryNumber"
                                label="Инвентарный номер"
                                :error="inventoryError"
                            />
                        </div>
                    </div>

                    <div class="d-flex justify-content-end gap-2">
                        <button
                            type="button"
                            class="btn btn-outline-secondary"
                            @click="closeCopyForm"
                        >
                            Отмена
                        </button>

                        <button type="submit" class="btn btn-primary">Сохранить</button>
                    </div>
                </form>
            </div>
        </section>
    </template>
</template>
