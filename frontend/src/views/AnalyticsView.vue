<script setup>
    import { computed, onMounted, ref, watch } from "vue";
    import { Bar, Doughnut, Line } from "vue-chartjs";
    import {
        Chart as ChartJS,
        ArcElement,
        BarElement,
        CategoryScale,
        Legend,
        LinearScale,
        LineElement,
        PointElement,
        Tooltip,
    } from "chart.js";
    import {
        getDebtorsReport,
        getLoansReport,
        getPublicationGenres,
        getStatistics,
    } from "../api/index.js";

    ChartJS.register(
        ArcElement,
        BarElement,
        CategoryScale,
        Legend,
        LinearScale,
        LineElement,
        PointElement,
        Tooltip,
    );

    const dateFrom = ref("");
    const dateTo = ref("");
    const genre = ref("");
    const genres = ref([]);
    const statistics = ref(null);
    const loading = ref(false);
    const downloading = ref(false);
    const errorMessage = ref("");
    const genresError = ref("");
    const downloadError = ref("");

    const filters = computed(() => ({
        date_from: dateFrom.value,
        date_to: dateTo.value,
        genre: genre.value,
    }));
    const periodError = computed(() =>
        dateFrom.value && dateTo.value && dateFrom.value > dateTo.value
            ? "Начало периода не может быть позже окончания"
            : "",
    );

    let requestId = 0;

    async function loadStatistics() {
        const currentRequest = ++requestId;
        statistics.value = null;
        errorMessage.value = "";
        downloadError.value = "";

        if (periodError.value) {
            loading.value = false;
            return;
        }

        loading.value = true;
        try {
            const result = await getStatistics(filters.value);
            if (currentRequest === requestId) {
                statistics.value = result;
            }
        } catch (error) {
            if (currentRequest === requestId) {
                errorMessage.value = error.message;
            }
        } finally {
            if (currentRequest === requestId) {
                loading.value = false;
            }
        }
    }

    async function loadGenres() {
        genresError.value = "";
        try {
            genres.value = await getPublicationGenres();
        } catch (error) {
            genresError.value = error.message;
        }
    }

    function resetFilters() {
        dateFrom.value = "";
        dateTo.value = "";
        genre.value = "";
    }

    function monthLabel(month) {
        const [year, number] = month.split("-");
        return `${number}.${year}`;
    }

    const monthlyData = computed(() => ({
        labels: statistics.value.monthly.map((item) => monthLabel(item.month)),
        datasets: [
            {
                label: "Выдачи",
                data: statistics.value.monthly.map((item) => item.count),
                borderColor: "#198754",
                backgroundColor: "#198754",
                tension: 0,
                pointRadius: 3,
            },
        ],
    }));
    const monthlyOptions = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
            x: { title: { display: true, text: "Месяц" }, ticks: { maxTicksLimit: 8 } },
            y: {
                beginAtZero: true,
                title: { display: true, text: "Количество выдач, шт." },
                ticks: { precision: 0 },
            },
        },
    };

    const popularityData = computed(() => ({
        labels: statistics.value.popularity.map((item) => item.title),
        datasets: [
            {
                label: "Выдачи",
                data: statistics.value.popularity.map((item) => item.count),
                backgroundColor: "#0d6efd",
                maxBarThickness: 24,
            },
        ],
    }));
    const popularityHeight = computed(() =>
        Math.max(260, statistics.value.popularity.length * 34 + 55),
    );
    const popularityOptions = {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            legend: { display: false },
            tooltip: {
                callbacks: {
                    afterTitle: (items) => statistics.value?.popularity[items[0].dataIndex]?.author,
                },
            },
        },
        scales: {
            x: {
                beginAtZero: true,
                title: { display: true, text: "Количество выдач, шт." },
                ticks: { precision: 0 },
            },
            y: {
                title: { display: true, text: "Издание" },
                ticks: {
                    autoSkip: false,
                    callback(value) {
                        const label = this.getLabelForValue(value);
                        const limit = this.chart.width < 380 ? 12 : 20;
                        return label.length > limit ? `${label.slice(0, limit - 1)}…` : label;
                    },
                },
            },
        },
    };

    const statusData = computed(() => ({
        labels: ["Активные", "Просроченные", "Завершенные"],
        datasets: [
            {
                data: [
                    statistics.value.counts.active,
                    statistics.value.counts.overdue,
                    statistics.value.counts.completed,
                ],
                backgroundColor: ["#0d6efd", "#dc3545", "#198754"],
            },
        ],
    }));
    const statusOptions = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
    };

    async function downloadReport(type) {
        if (loading.value || downloading.value || !statistics.value || periodError.value) {
            return;
        }

        downloading.value = true;
        downloadError.value = "";
        try {
            const isDebtors = type === "debtors";
            const blob = isDebtors
                ? await getDebtorsReport(filters.value)
                : await getLoansReport(filters.value);
            const url = URL.createObjectURL(blob);
            const link = document.createElement("a");
            link.href = url;
            link.download = isDebtors ? "Список должников.xlsx" : "Отчет о выдачах.pdf";
            document.body.appendChild(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
        } catch (error) {
            downloadError.value = error.message;
        } finally {
            downloading.value = false;
        }
    }

    watch([dateFrom, dateTo, genre], loadStatistics);
    onMounted(() => {
        loadGenres();
        loadStatistics();
    });
</script>

<template>
    <h1 class="h3 mb-3">Аналитика</h1>

    <div class="row g-3 mb-3">
        <div class="col-sm-6 col-xl-3">
            <label for="date-from" class="form-label">Период с</label>
            <input
                id="date-from"
                v-model="dateFrom"
                type="date"
                class="form-control"
                :class="{ 'is-invalid': periodError }"
                :disabled="downloading"
            />
        </div>
        <div class="col-sm-6 col-xl-3">
            <label for="date-to" class="form-label">Период по</label>
            <input
                id="date-to"
                v-model="dateTo"
                type="date"
                class="form-control"
                :class="{ 'is-invalid': periodError }"
                :disabled="downloading"
            />
        </div>
        <div class="col-sm-8 col-xl-4">
            <label for="genre" class="form-label">Жанр</label>
            <select
                id="genre"
                v-model="genre"
                class="form-select"
                :disabled="downloading || !!genresError"
            >
                <option value="">Все жанры</option>
                <option v-for="item in genres" :key="item" :value="item">{{ item }}</option>
            </select>
        </div>
        <div class="col-sm-4 col-xl-2 d-flex align-items-end">
            <button
                type="button"
                class="btn btn-outline-secondary w-100"
                @click="resetFilters"
                :disabled="downloading"
            >
                Сбросить
            </button>
        </div>
    </div>
    <p class="small text-secondary">Если даты не указаны, учитываются все выдачи.</p>
    <div v-if="genresError" class="alert alert-danger" role="alert">
        Не удалось загрузить жанры: {{ genresError }}
        <button type="button" class="btn btn-sm btn-outline-danger ms-2" @click="loadGenres">
            Повторить
        </button>
    </div>
    <div v-if="periodError" class="alert alert-danger" role="alert">{{ periodError }}</div>
    <div v-else-if="errorMessage" class="alert alert-danger" role="alert">
        {{ errorMessage }}
        <button type="button" class="btn btn-sm btn-outline-danger ms-2" @click="loadStatistics">
            Повторить
        </button>
    </div>
    <p v-else-if="loading" class="text-secondary" role="status">Загрузка...</p>

    <template v-else-if="statistics">
        <div class="row g-3 mb-3">
            <div class="col-sm-4">
                <div class="card h-100">
                    <div class="card-body">
                        <div>Всего выдач</div>
                        <div class="h3 mb-0">{{ statistics.counts.total }}</div>
                    </div>
                </div>
            </div>
            <div class="col-sm-4">
                <div class="card h-100">
                    <div class="card-body">
                        <div>Завершено</div>
                        <div class="h3 mb-0">{{ statistics.counts.completed }}</div>
                    </div>
                </div>
            </div>
            <div class="col-sm-4">
                <div class="card h-100">
                    <div class="card-body">
                        <div>Просрочено</div>
                        <div class="h3 mb-0">{{ statistics.counts.overdue }}</div>
                    </div>
                </div>
            </div>
        </div>
        <div class="row g-3">
            <div class="col-xl-6">
                <section class="card h-100">
                    <div class="card-body">
                        <h2 class="h5">Выдачи по месяцам</h2>
                        <div v-if="statistics.monthly.length" class="chart-container">
                            <Line
                                :data="monthlyData"
                                :options="monthlyOptions"
                                aria-label="Выдачи по месяцам"
                            />
                        </div>
                        <p v-else class="text-secondary mb-0">
                            Нет данных за выбранный период и жанр.
                        </p>
                    </div>
                </section>
            </div>
            <div class="col-xl-6">
                <section class="card h-100">
                    <div class="card-body">
                        <h2 class="h5">Популярность изданий</h2>
                        <div v-if="statistics.popularity.length" class="popularity-scroll">
                            <div
                                class="position-relative"
                                :style="{ height: `${popularityHeight}px` }"
                            >
                                <Bar
                                    :data="popularityData"
                                    :options="popularityOptions"
                                    aria-label="Популярность изданий"
                                />
                            </div>
                        </div>
                        <p v-else class="text-secondary mb-0">
                            Нет данных за выбранный период и жанр.
                        </p>
                    </div>
                </section>
            </div>
            <div class="col-xl-6">
                <section class="card h-100">
                    <div class="card-body">
                        <h2 class="h5">Состояния выдач</h2>
                        <div v-if="statistics.counts.total" class="chart-container">
                            <Doughnut
                                :data="statusData"
                                :options="statusOptions"
                                aria-label="Распределение выдач по состояниям"
                            />
                        </div>
                        <p v-else class="text-secondary">Нет выдач по выбранным фильтрам.</p>
                        <div class="d-flex flex-wrap justify-content-center gap-3 small mt-2">
                            <span
                                ><span class="text-primary">●</span> Активные:
                                {{ statistics.counts.active }}</span
                            >
                            <span
                                ><span class="text-danger">●</span> Просроченные:
                                {{ statistics.counts.overdue }}</span
                            >
                            <span
                                ><span class="text-success">●</span> Завершенные:
                                {{ statistics.counts.completed }}</span
                            >
                        </div>
                    </div>
                </section>
            </div>
            <div class="col-xl-6">
                <section class="card h-100">
                    <div class="card-body">
                        <h2 class="h5">Отчетные документы</h2>
                        <p class="text-secondary">Документы формируются по выбранным фильтрам.</p>
                        <div class="d-flex flex-wrap gap-2">
                            <button
                                type="button"
                                class="btn btn-primary"
                                :disabled="downloading"
                                @click="downloadReport('debtors')"
                            >
                                Список задолжников (XLSX)
                            </button>
                            <button
                                type="button"
                                class="btn btn-outline-primary"
                                :disabled="downloading"
                                @click="downloadReport('loans')"
                            >
                                Отчет о выдачах (PDF)
                            </button>
                        </div>
                        <p v-if="downloading" class="text-secondary mt-3 mb-0" role="status">
                            Формирование документа...
                        </p>
                        <div v-if="downloadError" class="alert alert-danger mt-3 mb-0" role="alert">
                            {{ downloadError }}
                        </div>
                    </div>
                </section>
            </div>
        </div>
    </template>
</template>

<style scoped>
    .chart-container {
        position: relative;
        height: 260px;
    }

    .popularity-scroll {
        max-height: 320px;
        overflow-y: auto;
    }
</style>
