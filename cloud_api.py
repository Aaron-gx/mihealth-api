"""APK-derived health cloud bindings for com.mi.health 3.59.0 (359000).

This module performs no login, file/config read or network work on import.
Inject a MiHealthClient (or a fake implementing call). Fixed endpoint routes,
HTTP verbs, JSON aliases and model types come from the local APK declarations;
server availability and device behavior are not established by these bindings.

All potentially mutating operations disable automatic transport retries.
Methods remain explicit calls; constructing this object sends nothing.
"""
from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class CloudEndpoint:
    method: str
    path: str
    prefix: str
    has_data: bool
    changes_state: bool
    request_model: str | None = None
    signature_prefix: str = ""


# HTTP bindings corroborated by ekm$a.e(Annotation)V, classes12.dex code
# offset 2135196: kub -> GET, d7j -> POST. APK SHA-256:
# 3f821b273bbfd02c2f71ddb78a07f7b51cf109d045b58499cbd7d297dd628250
_ENDPOINT_DATA = {'FDSApiService.getAlgoFileUploadUrl': ('GET',
                                        'algorithm/gen_file_upload_url',
                                        '/healthapp/',
                                        True,
                                        True,
                                        'com.xiaomi.fit.fitness.persist.server.data.GetAlgoFileUrlParam'),
 'FDSApiService.getFDSDownloadUrl': ('GET',
                                     'service/gen_download_url',
                                     '/healthapp/',
                                     True,
                                     False,
                                     'com.xiaomi.fit.fitness.persist.server.data.FDSRequestParam'),
 'FDSApiService.getFDSUploadUrl': ('GET',
                                   'service/gen_upload_url',
                                   '/healthapp/',
                                   True,
                                   True,
                                   'com.xiaomi.fit.fitness.persist.server.data.FDSRequestParam'),
 'FitnessApiService.deleteFitnessData': ('POST',
                                         'data/delete_fitness_data',
                                         '/app/v1/',
                                         True,
                                         True,
                                         'com.xiaomi.fit.fitness.persist.server.data.DeleteFitnessData'),
 'FitnessApiService.deleteMedicalData': ('POST',
                                         'data/delete_medical_data',
                                         '/app/v1/',
                                         True,
                                         True,
                                         'com.xiaomi.fit.fitness.persist.server.data.DeleteFitnessData'),
 'FitnessApiService.deleteProjectData': ('POST',
                                         'data/delete_project_data',
                                         '/app/v1/',
                                         True,
                                         True,
                                         'com.xiaomi.fit.fitness.persist.server.data.DeleteProjectParams'),
 'FitnessApiService.deleteSportRecords': ('POST',
                                          'data/delete_sport_records',
                                          '/app/v1/',
                                          True,
                                          True,
                                          'com.xiaomi.fit.fitness.persist.server.data.DeleteFitnessData'),
 'FitnessApiService.deleteStatData': ('POST',
                                      'statistics/delete_stat_data',
                                      '/app/v1/',
                                      True,
                                      True,
                                      'com.xiaomi.fit.fitness.persist.server.data.DeleteStatParams'),
 'FitnessApiService.getAggregatedDataByTime': ('GET',
                                               'data/get_aggregated_fitness_data_by_time',
                                               '/app/v1/',
                                               True,
                                               False,
                                               'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateFitnessDataByTimeParam'),
 'FitnessApiService.getAggregatedDataByWM': ('GET',
                                             'data/get_aggregated_fitness_data_by_watermark',
                                             '/app/v1/',
                                             True,
                                             False,
                                             'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateFitnessDataByWaterMarkParam'),
 'FitnessApiService.getBatchSportSummary': ('GET',
                                            'statistics/batch_get_sport_summary',
                                            '/app/v1/',
                                            True,
                                            False,
                                            'com.xiaomi.fit.fitness.persist.server.data.GetBatchSportSummary'),
 'FitnessApiService.getCurWeekTrainingPlan': ('GET', 'smart_running/week_plan', '/app/v1/', False, False, None),
 'FitnessApiService.getFitnessDataByTime': ('GET',
                                            'data/get_fitness_data_by_time',
                                            '/app/v1/',
                                            True,
                                            False,
                                            'com.xiaomi.fit.fitness.persist.server.data.GetFitnessDataByTime'),
 'FitnessApiService.getFitnessDataByWM': ('GET',
                                          'data/get_fitness_data_by_watermark',
                                          '/app/v1/',
                                          True,
                                          False,
                                          'com.xiaomi.fit.fitness.persist.server.data.GetFitnessDataByWM'),
 'FitnessApiService.getLatestFitnessData': ('GET',
                                            'data/get_latest_fitness_data',
                                            '/app/v1/',
                                            True,
                                            False,
                                            'com.xiaomi.fit.fitness.persist.server.data.LatestFitnessDataParam'),
 'FitnessApiService.getLatestMedicalData': ('GET',
                                            'data/get_latest_medical_data',
                                            '/app/v1/',
                                            True,
                                            False,
                                            'com.xiaomi.fit.fitness.persist.server.data.LatestFitnessDataParam'),
 'FitnessApiService.getLatestSportReport': ('GET',
                                            'data/get_latest_sport_record',
                                            '/app/v1/',
                                            True,
                                            False,
                                            'com.xiaomi.fit.fitness.persist.server.data.LatestSportReportParam'),
 'FitnessApiService.getMaxWaterMark': ('GET', 'data/get_max_watermark', '/app/v1/', True, False, None),
 'FitnessApiService.getMedicalDataByTime': ('GET',
                                            'data/get_medical_data_by_time',
                                            '/app/v1/',
                                            True,
                                            False,
                                            'com.xiaomi.fit.fitness.persist.server.data.GetFitnessDataByTime'),
 'FitnessApiService.getMedicalDataByWM': ('GET',
                                          'data/get_medical_data_by_watermark',
                                          '/app/v1/',
                                          True,
                                          False,
                                          'com.xiaomi.fit.fitness.persist.server.data.GetFitnessDataByWM'),
 'FitnessApiService.getProjectDataByTime': ('GET',
                                            'data/get_project_data_by_time',
                                            '/app/v1/',
                                            True,
                                            False,
                                            'com.xiaomi.fit.fitness.persist.server.data.GetProjectByTimeParams'),
 'FitnessApiService.getProjectDataByWM': ('GET',
                                          'data/get_project_data_by_watermark',
                                          '/app/v1/',
                                          True,
                                          False,
                                          'com.xiaomi.fit.fitness.persist.server.data.GetProjectByWMParams'),
 'FitnessApiService.getProjectMaxWaterMark': ('GET',
                                              'data/get_max_project_data_watermark',
                                              '/app/v1/',
                                              False,
                                              False,
                                              None),
 'FitnessApiService.getRelativeAggregatedData': ('GET',
                                                 'relatives/get_aggregated_data',
                                                 '/app/v1/',
                                                 True,
                                                 False,
                                                 'com.xiaomi.fit.fitness.persist.server.data.GetDetailDataParam'),
 'FitnessApiService.getRelativeFitnessData': ('GET',
                                              'relatives/get_fitness_data',
                                              '/app/v1/',
                                              True,
                                              False,
                                              'com.xiaomi.fit.fitness.persist.server.data.GetDetailDataParam'),
 'FitnessApiService.getRelativeLatestData': ('GET',
                                             'relatives/get_latest_data',
                                             '/app/v1/',
                                             True,
                                             False,
                                             'com.xiaomi.fit.fitness.persist.server.data.GetLatestDataParam'),
 'FitnessApiService.getSportCategories': ('GET',
                                          'data/get_sport_category_list',
                                          '/app/v1/',
                                          True,
                                          False,
                                          'com.xiaomi.fit.fitness.persist.server.data.SportCategoryKey'),
 'FitnessApiService.getSportRecordsByTime': ('GET',
                                             'data/get_sport_records_by_time',
                                             '/app/v1/',
                                             True,
                                             False,
                                             'com.xiaomi.fit.fitness.persist.server.data.GetSportReportByTime'),
 'FitnessApiService.getSportRecordsByWM': ('GET',
                                           'data/get_sport_records_by_watermark',
                                           '/app/v1/',
                                           True,
                                           False,
                                           'com.xiaomi.fit.fitness.persist.server.data.GetSportReportByWM'),
 'FitnessApiService.getSportSummary': ('GET',
                                       'statistics/scan_sport_summary',
                                       '/app/v1/',
                                       True,
                                       False,
                                       'com.xiaomi.fit.fitness.persist.server.data.GetSportSummary'),
 'FitnessApiService.getStatDataByTime': ('GET',
                                         'statistics/get_stat_data_by_time',
                                         '/app/v1/',
                                         True,
                                         False,
                                         'com.xiaomi.fit.fitness.persist.server.data.GetStatByTimeParams'),
 'FitnessApiService.getStatDataByWM': ('GET',
                                       'statistics/get_stat_data_by_watermark',
                                       '/app/v1/',
                                       True,
                                       False,
                                       'com.xiaomi.fit.fitness.persist.server.data.GetStatByWMParams'),
 'FitnessApiService.getStatMaxWaterMark': ('GET',
                                           'statistics/get_max_watermark',
                                           '/app/v1/',
                                           True,
                                           False,
                                           'com.xiaomi.fit.fitness.persist.server.data.GetStatMaxWMParams'),
 'FitnessApiService.getSwitchDanceData': ('POST', 'just_dance/static_data_list', '/app/v1/', True, False, None),
 'FitnessApiService.migrateNotify': ('GET',
                                     'statistics/mark_migrate_hlthcenter',
                                     '/app/v1/',
                                     True,
                                     True,
                                     'com.xiaomi.fit.fitness.persist.server.data.MarkMigrate'),
 'FitnessApiService.reportSportSyncInfo': ('POST',
                                           'statistics/report_sports_sync_info',
                                           '/app/v1/',
                                           True,
                                           True,
                                           'com.xiaomi.fit.fitness.persist.server.data.UpSportSyncInfo'),
 'FitnessApiService.syncHMDataToServer': ('POST',
                                          'data/up_huami_raw_data',
                                          '/app/v1/',
                                          True,
                                          True,
                                          'com.xiaomi.fit.fitness.export.data.item.HMDataParams'),
 'FitnessApiService.syncThirdPartyDataToServer': ('POST',
                                                  'data/up_third_raw_data',
                                                  '/app/v1/',
                                                  True,
                                                  True,
                                                  'com.xiaomi.fit.fitness.export.data.item.ThirdPartyDataParam'),
 'FitnessApiService.triggerStat': ('POST',
                                   'statistics/trigger_stat',
                                   '/app/v1/',
                                   True,
                                   True,
                                   'com.xiaomi.fit.fitness.persist.server.data.TriggerStatParams'),
 'FitnessApiService.upAggregatedData': ('POST',
                                        'data/up_aggregated_fitness_data',
                                        '/app/v1/',
                                        True,
                                        True,
                                        'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateRequestBody'),
 'FitnessApiService.upProjectData': ('POST',
                                     'data/up_project_data',
                                     '/app/v1/',
                                     True,
                                     True,
                                     'com.xiaomi.fit.fitness.persist.server.data.UpProjectParams'),
 'FitnessApiService.uploadFitnessData': ('POST',
                                         'data/up_fitness_data',
                                         '/app/v1/',
                                         True,
                                         True,
                                         'com.xiaomi.fit.fitness.persist.server.data.UploadFitnessDataParam'),
 'FitnessApiService.uploadMedicalData': ('POST',
                                         'data/up_medical_data',
                                         '/app/v1/',
                                         True,
                                         True,
                                         'com.xiaomi.fit.fitness.persist.server.data.UploadFitnessDataParam'),
 'FitnessApiService.uploadSportRecord': ('POST',
                                         'data/up_sport_records',
                                         '/app/v1/',
                                         True,
                                         True,
                                         'com.xiaomi.fit.fitness.persist.server.data.UploadSportReportParam'),
 'FitnessApiService.uploadSwitchDanceData': ('POST', 'just_dance/static_data', '/app/v1/', True, True, None),
 'RouteService.cancelCreateRoute': ('POST', 'running_route/route_cancel', '/app/v1/', True, True, None),
 'RouteService.collectRoute': ('GET', 'running_route/route_toggle_collect', '/app/v1/', True, True, None),
 'RouteService.getCityRouteCounts': ('GET', 'running_route/route_support_city', '/app/v1/', True, False, None),
 'RouteService.getCollectList': ('GET', 'running_route/get_collect_list', '/app/v1/', True, False, None),
 'RouteService.getEmptyLandModeList': ('GET', 'running_route/route_space_list', '/app/v1/', True, False, None),
 'RouteService.getProgressRoute': ('GET', 'running_route/get_progress_route', '/app/v1/', False, False, None),
 'RouteService.getRankingList': ('GET', 'running_route/get_rank', '/app/v1/', True, False, None),
 'RouteService.getRouteDetail': ('GET', 'running_route/get_route_detail', '/app/v1/', True, False, None),
 'RouteService.getRouteHistory': ('GET', 'running_route/history', '/app/v1/', True, False, None),
 'RouteService.getRouteList': ('GET', 'running_route/get_route_list', '/app/v1/', True, False, None),
 'RouteService.getRouteRecommend': ('GET', 'running_route/get_route_recommend', '/app/v1/', True, False, None),
 'RouteService.getRouteStrategyList': ('GET', 'running_route/route_strategy_list', '/app/v1/', True, False, None),
 'RouteService.getRouteStyleList': ('GET', 'running_route/route_style_list', '/app/v1/', True, False, None),
 'RouteService.getRunningRecordBoundStatus': ('GET', 'running_route/get_status', '/app/v1/', True, False, None),
 'RouteService.getRunningRouteInlet': ('GET', 'running_route/show_banner', '/app/v1/', False, False, None),
 'RouteService.getRunningRouteSupport': ('GET', 'running_route/support_open_city', '/app/v1/', True, False, None),
 'RouteService.postUserRouteStrategy': ('POST', 'running_route/user_route_strategy', '/app/v1/', True, True, None),
 'RouteService.routeClockIn': ('GET', 'running_route/clock_in', '/app/v1/', True, True, None),
 'TrackService.deleteRoutes': ('POST', 'running_route/delete_user_routes', '/app/v1/', True, True, None),
 'TrackService.getTrackRunningRouteUploadUrl': ('POST', 'running_route/gen_upload_url', '/app/v1/', True, True, None),
 'TrackService.getUserRoutesInfo': ('POST', 'running_route/get_user_routes_info', '/app/v1/', True, False, None),
 'TrackService.getUserRoutesList': ('POST', 'running_route/get_user_routes_list', '/app/v1/', True, False, None),
 'TrackService.uploadUserRoute': ('POST', 'running_route/upload_user_route', '/app/v1/', True, True, None),
 'TrainingPlanApiService.checkForceStop': ('GET', 'smart_running/force_stop_check', '/app/v1/', False, False, None),
 'TrainingPlanApiService.closeForceStopBubble': ('POST',
                                                 'smart_running/plan_report/click_bubble',
                                                 '/app/v1/',
                                                 True,
                                                 True,
                                                 None),
 'TrainingPlanApiService.confirmUserInfo': ('POST', 'smart_running/improve/user_info', '/app/v1/', True, True, None),
 'TrainingPlanApiService.generateAbilityPlan': ('POST', 'smart_running/improve/generate', '/app/v1/', True, True, None),
 'TrainingPlanApiService.generateHabitPlan': ('POST', 'smart_running/build/adjust', '/app/v1/', True, True, None),
 'TrainingPlanApiService.getAbilityPlanDetailSummary': ('POST',
                                                        'smart_running/improve/summary',
                                                        '/app/v1/',
                                                        True,
                                                        False,
                                                        None),
 'TrainingPlanApiService.getAbilityRunningCourseInfo': ('POST',
                                                        'smart_running/improve/course_detail',
                                                        '/app/v1/',
                                                        True,
                                                        False,
                                                        None),
 'TrainingPlanApiService.getHabitPlanDetail': ('GET', 'smart_running/build/detail', '/app/v1/', False, False, None),
 'TrainingPlanApiService.getHabitPlanHomeDetail': ('POST',
                                                   'smart_running/build/summary',
                                                   '/app/v1/',
                                                   True,
                                                   False,
                                                   None),
 'TrainingPlanApiService.getHabitPlanImproveCheck': ('GET',
                                                     'smart_running/build/improve_check',
                                                     '/app/v1/',
                                                     False,
                                                     False,
                                                     None),
 'TrainingPlanApiService.getHabitPlanSettings': ('POST', 'smart_running/remind_info', '/app/v1/', True, False, None),
 'TrainingPlanApiService.getHabitPlanSuggest': ('POST', 'smart_running/build/suggest', '/app/v1/', True, False, None),
 'TrainingPlanApiService.getPlanEntranceInfo': ('GET', 'smart_running/entrance', '/app/v1/', False, False, None),
 'TrainingPlanApiService.getPlanSportReport': ('POST',
                                               'smart_running/plan_report/sport_record',
                                               '/app/v1/',
                                               True,
                                               False,
                                               None),
 'TrainingPlanApiService.getPlanTypeList': ('GET', 'smart_running/plan_list', '/app/v1/', False, False, None),
 'TrainingPlanApiService.getSportPlanSettings': ('POST', 'plan/remind_info', '/app/v1/', True, False, None),
 'TrainingPlanApiService.getTheSportReport': ('POST', 'smart_running/sport_record', '/app/v1/', True, False, None),
 'TrainingPlanApiService.getTrainPlanReport': ('POST', 'smart_running/plan_report', '/app/v1/', True, False, None),
 'TrainingPlanApiService.getTrainingPlanHistory': ('POST',
                                                   'smart_running/plan_report/history',
                                                   '/app/v1/',
                                                   True,
                                                   False,
                                                   None),
 'TrainingPlanApiService.getUserAbility': ('GET', 'smart_running/improve/user_ability', '/app/v1/', False, False, None),
 'TrainingPlanApiService.getWeekAbilityPlan': ('GET', 'smart_running/week_plan', '/app/v1/', False, False, None),
 'TrainingPlanApiService.habitPlanImproveReply': ('POST',
                                                  'smart_running/build/improve_reply',
                                                  '/app/v1/',
                                                  True,
                                                  True,
                                                  None),
 'TrainingPlanApiService.stopAbilityPlan': ('GET', 'smart_running/improve/terminate', '/app/v1/', False, True, None),
 'TrainingPlanApiService.terminateHabitPlan': ('GET', 'smart_running/build/teminate', '/app/v1/', False, True, None),
 'TrainingPlanApiService.updateAbilityPlanSettings': ('POST',
                                                      'smart_running/improve/adjust',
                                                      '/app/v1/',
                                                      True,
                                                      True,
                                                      None),
 'TrainingPlanApiService.updateHabitPlanSettings': ('POST',
                                                    'smart_running/build/setting',
                                                    '/app/v1/',
                                                    True,
                                                    True,
                                                    None),
 'TrainingPlanApiService.updateSportPlanSettings': ('POST', 'plan/remind_set', '/app/v1/', True, True, None),
 'WeightApiService.buildWeightLossPlan': ('POST',
                                          'plan/goal/weight_loss/build',
                                          '/app/v1/',
                                          True,
                                          True,
                                          'com.xiaomi.fitness.health.heat.data.WeightLossBuildRequest'),
 'WeightApiService.collectFood': ('POST',
                                  'diet/food_collect',
                                  '/app/v1/',
                                  True,
                                  True,
                                  'com.xiaomi.fitness.health.heat.data.FoodFavoriteData'),
 'WeightApiService.collectFoodCancel': ('GET',
                                        'diet/food_collect_cancel',
                                        '/app/v1/',
                                        True,
                                        True,
                                        'com.xiaomi.fitness.health.heat.data.FoodFavoriteCancelData'),
 'WeightApiService.deleteDietRecords': ('POST',
                                        'data/delete_diet_records',
                                        '/app/v1/',
                                        True,
                                        True,
                                        'com.xiaomi.fitness.health.heat.data.DeleteDietReportRequestParams'),
 'WeightApiService.getDailyConsumptionByTime': ('GET',
                                                'data/get_aggregated_fitness_data_by_time',
                                                '/app/v1/',
                                                True,
                                                False,
                                                'com.xiaomi.fitness.health.heat.data.DailyConsumptionRequest'),
 'WeightApiService.getDietRecordsByTime': ('GET',
                                           'data/get_diet_records_by_time',
                                           '/app/v1/',
                                           True,
                                           False,
                                           'com.xiaomi.fitness.health.heat.data.DietRecordsRequestParams'),
 'WeightApiService.getDietSuggestion': ('GET',
                                        'diet/diet_advice',
                                        '/app/v1/',
                                        True,
                                        False,
                                        'com.xiaomi.fitness.health.heat.data.HeatConsumptionRequest'),
 'WeightApiService.getDietSummary': ('GET',
                                     'statistics/batch_get_diet_summary',
                                     '/app/v1/',
                                     True,
                                     False,
                                     'com.xiaomi.fitness.health.heat.data.DietSummaryRequest'),
 'WeightApiService.getEstimateDate': ('GET',
                                      'plan/goal/weight_loss/estimate_date',
                                      '/app/v1/',
                                      True,
                                      False,
                                      'com.xiaomi.fitness.health.heat.data.EstimateDateRequest'),
 'WeightApiService.getEstimateWeight': ('GET',
                                        'plan/goal/weight_loss/estimate_weight',
                                        '/app/v1/',
                                        True,
                                        False,
                                        'com.xiaomi.fitness.health.heat.data.EstimateWeightRequest'),
 'WeightApiService.getFavoriteList': ('GET',
                                      'diet/food_collect_list',
                                      '/app/v1/',
                                      True,
                                      False,
                                      'com.xiaomi.fitness.health.heat.data.FavoriteListRequestParams'),
 'WeightApiService.getFoodDetail': ('GET',
                                    'diet/food_detail',
                                    '/app/v1/',
                                    True,
                                    False,
                                    'com.xiaomi.fitness.health.heat.data.FoodDetailRequestParams'),
 'WeightApiService.getFoodList': ('GET',
                                  'diet/food_list',
                                  '/app/v1/',
                                  True,
                                  False,
                                  'com.xiaomi.fitness.health.heat.data.FoodListRequestParams'),
 'WeightApiService.getHeatConsumptionData': ('GET',
                                             'diet/user_consumption',
                                             '/app/v1/',
                                             True,
                                             False,
                                             'com.xiaomi.fitness.health.heat.data.HeatConsumptionNewRequest'),
 'WeightApiService.getLastAchievedGoals': ('GET', 'data/last_achieved_goals', '/app/v1/', False, False, None),
 'WeightApiService.getSearchFood': ('GET',
                                    'diet/food_search',
                                    '/app/v1/',
                                    True,
                                    False,
                                    'com.xiaomi.fitness.health.heat.data.FoodSearchRequestParams'),
 'WeightApiService.getWeightLossToday': ('GET',
                                         'plan/goal/weight_loss/today',
                                         '/app/v1/',
                                         True,
                                         False,
                                         'com.xiaomi.fitness.health.heat.data.WeightLossTodayRequest'),
 'WeightApiService.getWeightLossUser': ('GET', 'plan/goal/weight_loss/user/get', '/app/v1/', False, False, None),
 'WeightApiService.isCollectFood': ('POST',
                                    'diet/food_collected',
                                    '/app/v1/',
                                    True,
                                    False,
                                    'com.xiaomi.fitness.health.heat.data.IsCollectFoodParams'),
 'WeightApiService.reportAchievedGoals': ('POST',
                                          'data/reoprt_achieved_goals',
                                          '/app/v1/',
                                          True,
                                          True,
                                          'com.xiaomi.fitness.health.heat.data.ReportAchievedGoalsRequest'),
 'WeightApiService.setWeightLossUserProfile': ('GET',
                                               'plan/goal/weight_loss/user/profile_set',
                                               '/app/v1/',
                                               True,
                                               True,
                                               'com.xiaomi.fitness.health.heat.data.WeightLossProfileSetRequest'),
 'WeightApiService.updateDietRecords': ('POST',
                                        'data/up_diet_records',
                                        '/app/v1/',
                                        True,
                                        True,
                                        'com.xiaomi.fitness.health.heat.data.UpdateDietReportRequestParams'),
 'WeightApiService.updateWeightLossPlan': ('POST',
                                           'plan/goal/weight_loss/update',
                                           '/app/v1/',
                                           True,
                                           True,
                                           'com.xiaomi.fitness.health.heat.data.WeightLossUpdateRequest')}

ENDPOINTS = {name: CloudEndpoint(*spec, signature_prefix="healthapp/" if name.startswith("FDSApiService.") else "")
             for name, spec in _ENDPOINT_DATA.items()}

# SerializedName aliases and nested DTO types; no server defaults are inferred.
_SCHEMAS = {'com.xiaomi.fit.fitness.export.data.item.HMDataParams': {'data': ('data',
                                                                   'com.xiaomi.fit.fitness.export.data.item.SyncHMDataModel')},
 'com.xiaomi.fit.fitness.export.data.item.SyncHMDataModel': {'did': ('did', None),
                                                             'key': ('key', None),
                                                             'time': ('time', None),
                                                             'value': ('value', None),
                                                             'zoneOffset': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.export.data.item.ThirdPartyDataModel': {'key': ('key', None),
                                                                 'sid': ('sid', None),
                                                                 'value': ('value', None)},
 'com.xiaomi.fit.fitness.export.data.item.ThirdPartyDataParam': {'dataList': ('datalist',
                                                                              'com.xiaomi.fit.fitness.export.data.item.ThirdPartyDataModel'),
                                                                 'extra': ('extra', None),
                                                                 'thirdPartyName': ('third_party', None),
                                                                 'token': ('token', None)},
 'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateFitnessData': {'key': ('key', None),
                                                                          'sid': ('sid', None),
                                                                          'sidList': ('source_sid_list', None),
                                                                          'tag': ('tag', None),
                                                                          'time': ('time', None),
                                                                          'value': ('value', None),
                                                                          'zoneName': ('zone_name', None),
                                                                          'zoneOffset': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateFitnessDataByTimeParam': {'hasMore': ('end_time', None),
                                                                                     'key': ('key', None),
                                                                                     'limit': ('limit', None),
                                                                                     'nextKey': ('next_key', None),
                                                                                     'reverse': ('reverse', None),
                                                                                     'startTime': ('start_time', None),
                                                                                     'tag': ('tag', None)},
 'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateFitnessDataByWaterMarkParam': {'limit': ('limit', None),
                                                                                          'phoneId': ('phone_id', None),
                                                                                          'tag': ('tag', None),
                                                                                          'watermark': ('watermark',
                                                                                                        None)},
 'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateRequestBody': {'dataList': ('data_list',
                                                                                       'com.xiaomi.fit.fitness.persist.dailyreport.bean.AggregateFitnessData'),
                                                                          'phoneId': ('phone_id', None)},
 'com.xiaomi.fit.fitness.persist.server.data.DeleteFitnessData': {'dataList': ('keys',
                                                                               'com.xiaomi.fit.fitness.persist.server.data.FitnessDataKey'),
                                                                  'phoneId': ('phone_id', None)},
 'com.xiaomi.fit.fitness.persist.server.data.DeleteProjectParams': {'keyList': ('keys',
                                                                                'com.xiaomi.fit.fitness.persist.server.data.ProjectDataKey'),
                                                                    'phoneId': ('phone_id', None)},
 'com.xiaomi.fit.fitness.persist.server.data.DeleteStatParams': {'keyList': ('keys',
                                                                             'com.xiaomi.fit.fitness.persist.server.data.StatDataKey')},
 'com.xiaomi.fit.fitness.persist.server.data.FDSItem': {'suffix': ('suffix', None), 'timeStamp': ('timestamp', None)},
 'com.xiaomi.fit.fitness.persist.server.data.FDSRequestParam': {'items': ('items',
                                                                          'com.xiaomi.fit.fitness.persist.server.data.FDSItem'),
                                                                'sid': ('did', None)},
 'com.xiaomi.fit.fitness.persist.server.data.FitnessDataKey': {'key': ('key', None),
                                                               'sid': ('sid', None),
                                                               'time': ('time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.FitnessDataModel': {'endTime': ('endTime', None),
                                                                 'isDeleted': ('deleted', None),
                                                                 'key': ('key', None),
                                                                 'sid': ('sid', None),
                                                                 'time': ('time', None),
                                                                 'value': ('value', None),
                                                                 'zoneName': ('zone_name', None),
                                                                 'zoneOffsetInSec': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetAlgoFileUrlParam': {'fileName': ('file_name', None),
                                                                    'fileTime': ('file_time', None),
                                                                    'sid': ('did', None),
                                                                    'suffix': ('suffix', None),
                                                                    'type': ('type', None),
                                                                    'zoneOffsetInSec': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetBatchSportSummary': {'key_list': ('key_list', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetDetailDataParam': {'endTime': ('end_time', None),
                                                                   'key': ('key', None),
                                                                   'limit': ('limit', None),
                                                                   'nextKey': ('next_key', None),
                                                                   'relativeId': ('relative_uid', None),
                                                                   'reverse': ('reverse', None),
                                                                   'startTime': ('start_time', None),
                                                                   'tag': ('tag', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetFitnessDataByTime': {'endTime': ('end_time', None),
                                                                     'key': ('key', None),
                                                                     'nextKey': ('next_key', None),
                                                                     'reverse': ('reverse', None),
                                                                     'startTime': ('start_time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetFitnessDataByWM': {'phoneId': ('phone_id', None),
                                                                   'waterMark': ('watermark', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetLatestDataParam': {'relativeId': ('relative_uid', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetProjectByTimeParams': {'endTime': ('end_time', None),
                                                                       'key': ('key', None),
                                                                       'limit': ('limit', None),
                                                                       'nextKey': ('next_key', None),
                                                                       'reverse': ('reverse', None),
                                                                       'startTime': ('start_time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetProjectByWMParams': {'limit': ('limit', None),
                                                                     'phoneId': ('phone_id', None),
                                                                     'waterMark': ('watermark', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetSportReportByTime': {'category': ('category', None),
                                                                     'endTime': ('end_time', None),
                                                                     'limit': ('limit', None),
                                                                     'nextKey': ('next_key', None),
                                                                     'reverse': ('reverse', None),
                                                                     'startTime': ('start_time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetSportReportByWM': {'limit': ('limit', None),
                                                                   'phoneId': ('phone_id', None),
                                                                   'waterMark': ('watermark', None),
                                                                   'withCheatInfo': ('with_cheat_info', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetSportSummary': {'category': ('category', None),
                                                                'end_time': ('end_time', None),
                                                                'granularity': ('granularity', None),
                                                                'limit': ('limit', None),
                                                                'next_key': ('next_key', None),
                                                                'start_time': ('start_time', None),
                                                                'stats_type': ('stats_type', None),
                                                                'zone_offset': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetStatByTimeParams': {'endTime': ('end_time', None),
                                                                    'key': ('key', None),
                                                                    'limit': ('limit', None),
                                                                    'nextKey': ('next_key', None),
                                                                    'reverse': ('reverse', None),
                                                                    'startTime': ('start_time', None),
                                                                    'tag': ('tag', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetStatByWMParams': {'key': ('key', None),
                                                                  'limit': ('limit', None),
                                                                  'tag': ('tag', None),
                                                                  'waterMark': ('watermark', None)},
 'com.xiaomi.fit.fitness.persist.server.data.GetStatMaxWMParams': {'key': ('key', None), 'tag': ('tag', None)},
 'com.xiaomi.fit.fitness.persist.server.data.LatestFitnessDataModel': {'key': ('key', None),
                                                                       'limit': ('limit', None),
                                                                       'time': ('time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.LatestFitnessDataParam': {'dataList': ('params',
                                                                                    'com.xiaomi.fit.fitness.persist.server.data.LatestFitnessDataModel')},
 'com.xiaomi.fit.fitness.persist.server.data.LatestSportReportParam': {'time': ('time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.MarkMigrate': {'supportECOSync': ('support_eco_sync', None),
                                                            'timeZone': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.server.data.ProjectDataKey': {'key': ('key', None),
                                                               'projectId': ('project_id', None),
                                                               'sid': ('sid', None),
                                                               'time': ('time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.ProjectDataModel': {'isDeleted': ('deleted', None),
                                                                 'key': ('key', None),
                                                                 'projectId': ('project_id', None),
                                                                 'sid': ('sid', None),
                                                                 'time': ('time', None),
                                                                 'value': ('value', None),
                                                                 'zoneOffset': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.server.data.SportCategoryKey': {'limit': ('limit', None),
                                                                 'next_key': ('next_key', None)},
 'com.xiaomi.fit.fitness.persist.server.data.SportReportModel': {'antiCheckResult': ('cheat_info', None),
                                                                 'category': ('category', None),
                                                                 'isDeleted': ('deleted', None),
                                                                 'key': ('key', None),
                                                                 'sid': ('sid', None),
                                                                 'time': ('time', None),
                                                                 'value': ('value', None),
                                                                 'zoneName': ('zone_name', None),
                                                                 'zoneOffsetInSec': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.server.data.SportSyncInfo': {'fileState': ('content_state', None),
                                                              'sportKey': ('sport_key',
                                                                           'com.xiaomi.fit.fitness.persist.server.data.FitnessDataKey'),
                                                              'trackPoint': ('track_point', None)},
 'com.xiaomi.fit.fitness.persist.server.data.StatDataKey': {'key': ('key', None),
                                                            'tag': ('tag', None),
                                                            'time': ('time', None)},
 'com.xiaomi.fit.fitness.persist.server.data.TriggerStatParams': {'key': ('key', None),
                                                                  'tag': ('tag', None),
                                                                  'zoneOffset': ('zone_offset', None)},
 'com.xiaomi.fit.fitness.persist.server.data.UpProjectParams': {'dataList': ('data_list',
                                                                             'com.xiaomi.fit.fitness.persist.server.data.ProjectDataModel'),
                                                                'phoneId': ('phone_id', None)},
 'com.xiaomi.fit.fitness.persist.server.data.UpSportSyncInfo': {'sportSyncList': ('sports_sync_info',
                                                                                  'com.xiaomi.fit.fitness.persist.server.data.SportSyncInfo')},
 'com.xiaomi.fit.fitness.persist.server.data.UploadFitnessDataParam': {'dataList': ('data_list',
                                                                                    'com.xiaomi.fit.fitness.persist.server.data.FitnessDataModel'),
                                                                       'phoneId': ('phone_id', None)},
 'com.xiaomi.fit.fitness.persist.server.data.UploadSportReportParam': {'phoneId': ('phone_id', None),
                                                                       'sportList': ('sport_records',
                                                                                     'com.xiaomi.fit.fitness.persist.server.data.SportReportModel')},
 'com.xiaomi.fitness.health.heat.data.CourseTag': {'group': ('group', None), 'values': ('values', None)},
 'com.xiaomi.fitness.health.heat.data.DailyConsumptionRequest': {'endTime': ('end_time', None),
                                                                 'key': ('key', None),
                                                                 'limit': ('limit', None),
                                                                 'nextKey': ('next_key', None),
                                                                 'reverse': ('reverse', None),
                                                                 'startTime': ('start_time', None),
                                                                 'tag': ('tag', None)},
 'com.xiaomi.fitness.health.heat.data.DeleteDietReportRequestContent': {'dining': ('dining', None),
                                                                        'sid': ('sid', None),
                                                                        'timestamp': ('time', None),
                                                                        'value': ('value', None)},
 'com.xiaomi.fitness.health.heat.data.DeleteDietReportRequestParams': {'keys': ('keys',
                                                                                'com.xiaomi.fitness.health.heat.data.DeleteDietReportRequestContent')},
 'com.xiaomi.fitness.health.heat.data.DietRecordsRequestParams': {'dining': ('dining', None),
                                                                  'end_time': ('end_time', None),
                                                                  'limit': ('limit', None),
                                                                  'next_key': ('next_key', None),
                                                                  'reverse': ('reverse', None),
                                                                  'start_time': ('start_time', None)},
 'com.xiaomi.fitness.health.heat.data.DietSummaryKey': {'granularity': ('granularity', None),
                                                        'statsType': ('stats_type', None),
                                                        'timestamp': ('time', None),
                                                        'zoneOffset': ('zone_offset', None)},
 'com.xiaomi.fitness.health.heat.data.DietSummaryRequest': {'keyList': ('key_list',
                                                                        'com.xiaomi.fitness.health.heat.data.DietSummaryKey')},
 'com.xiaomi.fitness.health.heat.data.EstimateDateRequest': {'habitNorm': ('habit_norm', None),
                                                             'weightGoal': ('weight_goal', None)},
 'com.xiaomi.fitness.health.heat.data.EstimateWeightRequest': {'birthday': ('birthday', None),
                                                               'gender': ('gender', None),
                                                               'height': ('height', None),
                                                               'weight': ('weight', None)},
 'com.xiaomi.fitness.health.heat.data.FavoriteListRequestParams': {'limit': ('limit', None),
                                                                   'next_key': ('next_key', None)},
 'com.xiaomi.fitness.health.heat.data.FoodDetailRequestParams': {'food_id': ('food_id', None),
                                                                 'food_name': ('food_name', None),
                                                                 'food_source': ('food_source', None)},
 'com.xiaomi.fitness.health.heat.data.FoodFavoriteCancelData': {'food_id': ('food_id', None),
                                                                'food_name': ('food_name', None),
                                                                'food_source': ('food_source', None)},
 'com.xiaomi.fitness.health.heat.data.FoodFavoriteData': {'calorie': ('calorie', None),
                                                          'carbohydrate': ('carbohydrate', None),
                                                          'defaultQuantity': ('defaultQuantity', None),
                                                          'fat': ('fat', None),
                                                          'food_id': ('food_id', None),
                                                          'food_name': ('food_name', None),
                                                          'food_source': ('food_source', None),
                                                          'healthLight': ('healthLight', None),
                                                          'img_url': ('img_url', None),
                                                          'protein': ('protein', None),
                                                          'quantifierList': ('quantifierList',
                                                                             'com.xiaomi.fitness.health.heat.data.QuantifierList'),
                                                          'quantity': ('quantity', None),
                                                          'unit': ('unit', None)},
 'com.xiaomi.fitness.health.heat.data.FoodListRequestParams': {'category_id': ('category_id', None)},
 'com.xiaomi.fitness.health.heat.data.FoodSearchRequestParams': {'word': ('word', None)},
 'com.xiaomi.fitness.health.heat.data.HeatConsumptionNewRequest': {'time': ('time', None)},
 'com.xiaomi.fitness.health.heat.data.HeatConsumptionRequest': {'date': ('date', None)},
 'com.xiaomi.fitness.health.heat.data.IsCollectFoodParams': {'food_id': ('food_id', None),
                                                             'food_name': ('food_name', None)},
 'com.xiaomi.fitness.health.heat.data.QuantifierList': {'id': ('id', None),
                                                        'quantifier': ('quantifier', None),
                                                        'quantity': ('quantity', None)},
 'com.xiaomi.fitness.health.heat.data.ReportAchievedGoalsRequest': {'planId': ('plan_id', None)},
 'com.xiaomi.fitness.health.heat.data.UpdateDietReportRequestContent': {'dining': ('dining', None),
                                                                        'sid': ('sid', None),
                                                                        'timestamp': ('time', None),
                                                                        'updateTime': ('update_time', None),
                                                                        'value': ('value', None),
                                                                        'zoneName': ('zone_name', None),
                                                                        'zoneOffset': ('zone_offset', None)},
 'com.xiaomi.fitness.health.heat.data.UpdateDietReportRequestParams': {'dataList': ('data_list',
                                                                                    'com.xiaomi.fitness.health.heat.data.UpdateDietReportRequestContent')},
 'com.xiaomi.fitness.health.heat.data.WeightLossBuildRequest': {'buildType': ('build_type', None),
                                                                'courseTags': ('course_tags',
                                                                               'com.xiaomi.fitness.health.heat.data.CourseTag'),
                                                                'dateGoal': ('date_goal', None),
                                                                'habitNorm': ('habit_norm', None),
                                                                'kcalDay': ('kcal_day', None),
                                                                'weightGoal': ('weight_goal', None)},
 'com.xiaomi.fitness.health.heat.data.WeightLossProfileSetRequest': {'birthday': ('birthday', None),
                                                                     'gender': ('gender', None),
                                                                     'height': ('height', None),
                                                                     'weight': ('weight', None)},
 'com.xiaomi.fitness.health.heat.data.WeightLossTodayRequest': {'planId': ('plan_id', None),
                                                                'todayStamp': ('today_stamp', None)},
 'com.xiaomi.fitness.health.heat.data.WeightLossUpdateContent': {'initializer': ('initializer',
                                                                                 'com.xiaomi.fitness.health.heat.data.WeightLossUpdateInitializer')},
 'com.xiaomi.fitness.health.heat.data.WeightLossUpdateInitializer': {'courseTags': ('course_tags',
                                                                                    'com.xiaomi.fitness.health.heat.data.CourseTag')},
 'com.xiaomi.fitness.health.heat.data.WeightLossUpdateMask': {'paths': ('paths', None)},
 'com.xiaomi.fitness.health.heat.data.WeightLossUpdateRequest': {'planContent': ('plan_content',
                                                                                 'com.xiaomi.fitness.health.heat.data.WeightLossUpdateContent'),
                                                                 'planId': ('plan_id', None),
                                                                 'planStatus': ('plan_status', None),
                                                                 'remindTime': ('remind_time', None),
                                                                 'reminderSwitch': ('reminder_switch', None),
                                                                 'updateMask': ('update_mask',
                                                                                'com.xiaomi.fitness.health.heat.data.WeightLossUpdateMask')}}


def _canonical_model(payload, model=None):
    """Apply the APK's SerializedName aliases without mutating caller objects."""
    if not isinstance(payload, dict):
        raise TypeError("request payload must be a dictionary")
    schema = _SCHEMAS.get(model, {})
    by_wire = {wire: (wire, nested) for wire, nested in schema.values()}
    out = {}
    for field, value in payload.items():
        if value is None:               # same omission as new Gson()
            continue
        wire, nested = schema.get(field, by_wire.get(field, (field, None)))
        if nested:
            if isinstance(value, (list, tuple)):
                value = [_canonical_model(item, nested) for item in value]
            elif isinstance(value, dict):
                value = _canonical_model(value, nested)
        if wire in out and out[wire] != value:
            raise ValueError(f"conflicting values for request field {wire}")
        out[wire] = value
    return out


class MiHealthCloudAPI:
    """Fixed-route bindings and common typed request builders.

    request("WeightApiService.getFoodList", {"category_id": ...}) exposes all
    fixed endpoints in ENDPOINTS. Model aliases such as dataList/params are
    normalized where the APK provides a DTO. For raw endpoints use canonical
    JSON from the caller evidence; no required fields or defaults are invented.

    Imports and construction are offline. Calling upload/delete/plan mutation
    methods changes the account, with automatic transport retries disabled.
    """

    def __init__(self, client):
        self.client = client

    def request(self, endpoint, payload=None):
        try:
            spec = ENDPOINTS[endpoint]
        except KeyError:
            raise ValueError(f"unknown fixed cloud endpoint: {endpoint}") from None
        if spec.has_data:
            body = _canonical_model({} if payload is None else payload, spec.request_model)
            params = {"data": json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)}
        else:
            if payload:
                raise ValueError(f"{endpoint} declares no JSON data parameter")
            params = {}
        kw = {"method": spec.method, "prefix": spec.prefix}
        if spec.signature_prefix:
            kw["signature_prefix"] = spec.signature_prefix
        if spec.changes_state:
            kw["retries"] = 0
            kw["allow_auth_refresh"] = False
        return self.client.call(spec.path, params, **kw)

    def get_current_week_training_plan(self):
        return self.request("FitnessApiService.getCurWeekTrainingPlan")

    def get_latest_medical_data(self, keys_with_limit):
        return self.request("FitnessApiService.getLatestMedicalData",
                            {"params": [{"key": key, "limit": limit} for key, limit in keys_with_limit]})

    def get_latest_sport_record(self, time=None):
        return self.request("FitnessApiService.getLatestSportReport", {"time": time})

    def get_medical_data_by_time(self, key, start_sec, end_sec, reverse=True, next_key=None):
        return self.request("FitnessApiService.getMedicalDataByTime",
                            {"key": key, "start_time": start_sec, "end_time": end_sec,
                             "reverse": reverse, "next_key": next_key})

    def get_medical_data_by_watermark(self, watermark, phone_id=""):
        return self.request("FitnessApiService.getMedicalDataByWM",
                            {"phone_id": phone_id, "watermark": watermark})

    def get_project_data_by_time(self, key, start_sec, end_sec, reverse=True, next_key=None, limit=None):
        return self.request("FitnessApiService.getProjectDataByTime",
                            {"key": key, "start_time": start_sec, "end_time": end_sec,
                             "reverse": reverse, "next_key": next_key, "limit": limit})

    def get_project_data_by_watermark(self, watermark, phone_id="", limit=None):
        return self.request("FitnessApiService.getProjectDataByWM",
                            {"phone_id": phone_id, "watermark": watermark, "limit": limit})

    def get_project_max_watermark(self):
        return self.request("FitnessApiService.getProjectMaxWaterMark")

    def get_stat_data_by_time(self, tag, key, start_time=None, end_time=None,
                              reverse=True, next_key=None, limit=50):
        """The APK omits the time window; explicit values are raw wire values.

        No time unit has been established for this dormant window contract.
        """
        return self.request("FitnessApiService.getStatDataByTime",
                            {"tag": tag, "key": key, "start_time": start_time, "end_time": end_time,
                             "reverse": reverse, "next_key": next_key, "limit": limit})

    def get_stat_data_by_watermark(self, tag, key, watermark, limit=None):
        return self.request("FitnessApiService.getStatDataByWM",
                            {"tag": tag, "key": key, "watermark": watermark, "limit": limit})

    def get_stat_max_watermark(self, tag, key):
        return self.request("FitnessApiService.getStatMaxWaterMark", {"tag": tag, "key": key})

    def get_aggregated_data_by_watermark(self, tag, watermark, phone_id="", limit=None):
        return self.request("FitnessApiService.getAggregatedDataByWM",
                            {"tag": tag, "watermark": watermark, "phone_id": phone_id, "limit": limit})

    def get_sport_categories(self, limit, next_key=None):
        return self.request("FitnessApiService.getSportCategories", {"limit": limit, "next_key": next_key})

    def get_batch_sport_summary(self, key_list):
        return self.request("FitnessApiService.getBatchSportSummary", {"key_list": list(key_list)})

    def get_relative_latest_data(self, relative_uid):
        return self.request("FitnessApiService.getRelativeLatestData", {"relative_uid": relative_uid})

    def get_relative_fitness_data(self, relative_uid, tag, key, start_sec, end_sec,
                                  reverse=True, next_key=None, limit=None):
        return self.request("FitnessApiService.getRelativeFitnessData",
                            {"relative_uid": relative_uid, "tag": tag, "key": key,
                             "start_time": start_sec, "end_time": end_sec, "reverse": reverse,
                             "next_key": next_key, "limit": limit})

    def upload_fitness_data(self, phone_id, data_list):
        return self.request("FitnessApiService.uploadFitnessData",
                            {"phone_id": phone_id, "data_list": list(data_list)})

    def upload_medical_data(self, phone_id, data_list):
        return self.request("FitnessApiService.uploadMedicalData",
                            {"phone_id": phone_id, "data_list": list(data_list)})

    def upload_sport_records(self, phone_id, sport_records):
        return self.request("FitnessApiService.uploadSportRecord",
                            {"phone_id": phone_id, "sport_records": list(sport_records)})

    def upload_project_data(self, phone_id, data_list):
        return self.request("FitnessApiService.upProjectData",
                            {"phone_id": phone_id, "data_list": list(data_list)})

    def upload_aggregated_data(self, phone_id, data_list):
        return self.request("FitnessApiService.upAggregatedData",
                            {"phone_id": phone_id, "data_list": list(data_list)})

    def delete_fitness_data(self, phone_id, keys):
        return self.request("FitnessApiService.deleteFitnessData", {"phone_id": phone_id, "keys": list(keys)})

    def delete_medical_data(self, phone_id, keys):
        return self.request("FitnessApiService.deleteMedicalData", {"phone_id": phone_id, "keys": list(keys)})

    def delete_sport_records(self, phone_id, keys):
        return self.request("FitnessApiService.deleteSportRecords", {"phone_id": phone_id, "keys": list(keys)})

    def delete_project_data(self, phone_id, keys):
        return self.request("FitnessApiService.deleteProjectData", {"phone_id": phone_id, "keys": list(keys)})

    def delete_stat_data(self, keys):
        return self.request("FitnessApiService.deleteStatData", {"keys": list(keys)})

    def upload_diet_records(self, data_list):
        return self.request("WeightApiService.updateDietRecords", {"data_list": list(data_list)})

    def delete_diet_records(self, keys):
        return self.request("WeightApiService.deleteDietRecords", {"keys": list(keys)})

    def get_diet_summary(self, key_list):
        required = {"granularity", "stats_type", "time", "zone_offset"}
        normalized = _canonical_model({"key_list": list(key_list)}, ENDPOINTS["WeightApiService.getDietSummary"].request_model)
        if any(not required.issubset(key) for key in normalized["key_list"]):
            raise ValueError("diet summary keys require granularity, stats_type, time and zone_offset")
        return self.request("WeightApiService.getDietSummary", normalized)

    def search_food(self, word):
        return self.request("WeightApiService.getSearchFood", {"word": word})

    def get_food_list(self, category_id):
        return self.request("WeightApiService.getFoodList", {"category_id": category_id})

    def get_food_detail(self, food_id, food_name, food_source):
        return self.request("WeightApiService.getFoodDetail",
                            {"food_id": food_id, "food_name": food_name, "food_source": food_source})

    def get_food_favorites(self, limit, next_key=None):
        return self.request("WeightApiService.getFavoriteList", {"limit": limit, "next_key": next_key})

    def collect_food(self, food):
        return self.request("WeightApiService.collectFood", food)

    def cancel_food_collection(self, food_id, food_name, food_source):
        return self.request("WeightApiService.collectFoodCancel",
                            {"food_id": food_id, "food_name": food_name, "food_source": food_source})

    def get_weight_loss_user(self):
        return self.request("WeightApiService.getWeightLossUser")

    def get_weight_loss_today(self, plan_id, today_stamp):
        return self.request("WeightApiService.getWeightLossToday", {"plan_id": plan_id, "today_stamp": today_stamp})

    def build_weight_loss_plan(self, plan):
        return self.request("WeightApiService.buildWeightLossPlan", plan)

    def update_weight_loss_plan(self, update):
        return self.request("WeightApiService.updateWeightLossPlan", update)

    def set_weight_loss_user_profile(self, birthday, gender, height, weight):
        return self.request("WeightApiService.setWeightLossUserProfile",
                            {"birthday": birthday, "gender": gender, "height": height, "weight": weight})

    def gen_fds_download_url(self, did, items):
        return self.request("FDSApiService.getFDSDownloadUrl", {"did": did, "items": list(items)})

    def gen_fds_upload_url(self, did, items):
        return self.request("FDSApiService.getFDSUploadUrl", {"did": did, "items": list(items)})

    def get_user_routes(self, start_time, limit=10, next_key="", reverse=False, origin_type=0):
        return self.request("TrackService.getUserRoutesList",
                            {"start_time": start_time, "limit": limit, "next_key": "" if next_key is None else next_key,
                             "reverse": reverse, "origin_type": origin_type})

    def get_user_route_info(self, route_ids):
        return self.request("TrackService.getUserRoutesInfo", {"route_ids": list(route_ids)})
