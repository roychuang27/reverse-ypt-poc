#!/usr/bin/env python3
"""Minimal YPT (Yeolpumta) API PoC CLI returning raw, unparsed API responses.

Includes verified convenience subcommands plus every API route discovered in
ypt-reverse (REPORT.md §5.5, analysis/paths.txt, and RetrofitAPI.java).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from adb_auth import DEFAULT_SESSION_FILE, import_jwt, write_session_atomic  # noqa: E402

REGION_URLS = {
    "global": "https://pi.tgclab.com",
    "china": "https://pi.pallo.cn",
}
_JWT_PREFIX_RE = re.compile(r"^JWT\s+", re.IGNORECASE)
_GLOBAL_VALUE_FLAGS = frozenset(
    {"--region", "--api-base", "--jwt", "--session-file", "--device-model", "--timeout"}
)

# All API entries extracted from ypt-reverse (default_method, path).
# Methods for RetrofitAPI.java & noctalia-plugins/ypt routes are verified;
# remaining entries use inferred defaults overridable with -X/--method.
API_ENTRIES: dict[str, tuple[str, str]] = {
    'Clicker/GetClickerReadingRooms': ('GET', '/Clicker/GetClickerReadingRooms'),
    'add-themes/': ('POST', '/add-themes/'),
    'ai/any/home': ('GET', '/ai/any/home'),
    'ai/any/home/addChat': ('POST', '/ai/any/home/addChat'),
    'ai/any/home/chat': ('GET', '/ai/any/home/chat'),
    'ai/any/translator': ('POST', '/ai/any/translator'),
    'ai/chat/group/notice/': ('GET', '/ai/chat/group/notice/'),
    'ai/chat/guide/': ('GET', '/ai/chat/guide/'),
    'ai/chat/profile/': ('GET', '/ai/chat/profile/'),
    'ai/chat/quota/': ('GET', '/ai/chat/quota/'),
    'ai/chat/sources/': ('GET', '/ai/chat/sources/'),
    'ai/chat/stream/': ('POST', '/ai/chat/stream/'),
    'ai/chat/summary/': ('GET', '/ai/chat/summary/'),
    'ai/flashcard/make': ('POST', '/ai/flashcard/make'),
    'ai/flashcard/status': ('GET', '/ai/flashcard/status'),
    'ai/user-api-key/': ('GET', '/ai/user-api-key/'),
    'ai_chat_images': ('GET', '/ai_chat_images'),
    'ai_guide/': ('GET', '/ai_guide/'),
    'api/academy/chat/context': ('GET', '/api/academy/chat/context'),
    'api/academy/chat/rooms/': ('GET', '/api/academy/chat/rooms/'),
    'api/academy/groups/': ('GET', '/api/academy/groups/'),
    'api/agt': ('GET', '/api/agt'),
    'apply/': ('POST', '/apply/'),
    'archived': ('GET', '/archived'),
    'auth/authorize': ('POST', '/auth/authorize'),
    'black': ('GET', '/black'),
    'bookGroup/list': ('GET', '/bookGroup/list'),
    'bookGroup/member/detail': ('GET', '/bookGroup/member/detail'),
    'bookShare/change/nickname': ('POST', '/bookShare/change/nickname'),
    'bookShare/change/notice': ('POST', '/bookShare/change/notice'),
    'bookShare/change/password': ('POST', '/bookShare/change/password'),
    'bookShare/chat': ('GET', '/bookShare/chat'),
    'bookShare/chat/setting': ('GET', '/bookShare/chat/setting'),
    'bookShare/folder/setting': ('GET', '/bookShare/folder/setting'),
    'bookShare/invite': ('POST', '/bookShare/invite'),
    'bookShare/make': ('POST', '/bookShare/make'),
    'bookShare/private/password': ('GET', '/bookShare/private/password'),
    'bookShare/setting': ('GET', '/bookShare/setting'),
    'bookShare/setting/memeberList': ('GET', '/bookShare/setting/memeberList'),
    'bookShare/setting/promote': ('GET', '/bookShare/setting/promote'),
    'bookShelf': ('GET', '/bookShelf'),
    'bookShelf/archived': ('GET', '/bookShelf/archived'),
    'bookShelf/folder': ('GET', '/bookShelf/folder'),
    'bookShelf/smart/read': ('GET', '/bookShelf/smart/read'),
    'bookshelf/book/download-url': ('GET', '/bookshelf/book/download-url'),
    'bookshelf/bookstore': ('GET', '/bookshelf/bookstore'),
    'brand/': ('GET', '/brand/'),
    'cafe_new': ('GET', '/cafe_new'),
    'cafe_new/lock': ('POST', '/cafe_new/lock'),
    'cafe_new/operation_notice': ('GET', '/cafe_new/operation_notice'),
    'cafe_new/post': ('GET', '/cafe_new/post'),
    'cafe_new/write': ('GET', '/cafe_new/write'),
    'cam/': ('GET', '/cam/'),
    'category': ('GET', '/category'),
    'category/categories': ('GET', '/category/categories'),
    'category/category-by-country': ('GET', '/category/category-by-country'),
    'category/check-user-category': ('GET', '/category/check-user-category'),
    'category/countries': ('GET', '/category/countries'),
    'challenge': ('GET', '/challenge'),
    'challenge/date-selection': ('GET', '/challenge/date-selection'),
    'challenge/detail': ('GET', '/challenge/detail'),
    'challenge/fee': ('GET', '/challenge/fee'),
    'challenge/ranking': ('GET', '/challenge/ranking'),
    'challenge/sleep': ('GET', '/challenge/sleep'),
    'challenge/sleep/intro': ('GET', '/challenge/sleep/intro'),
    'challenge/submit-day-off': ('POST', '/challenge/submit-day-off'),
    'challenge/submit-preview': ('POST', '/challenge/submit-preview'),
    'challenge/user-detail': ('GET', '/challenge/user-detail'),
    'challenges/': ('GET', '/challenges/'),
    'chat': ('GET', '/chat'),
    'chat/': ('GET', '/chat/'),
    'chat/group/meta': ('GET', '/chat/group/meta'),
    'chat/group/user': ('GET', '/chat/group/user'),
    'chat/sticker/user': ('GET', '/chat/sticker/user'),
    'chat/sticker/user/update': ('POST', '/chat/sticker/user/update'),
    'comments': ('GET', '/comments'),
    'community/comments': ('GET', '/community/comments'),
    'community/comments/like': ('POST', '/community/comments/like'),
    'community/comments/moderate': ('POST', '/community/comments/moderate'),
    'community/comments/report': ('POST', '/community/comments/report'),
    'community/me': ('GET', '/community/me'),
    'community/notifications': ('GET', '/community/notifications'),
    'community/notifications/delete': ('POST', '/community/notifications/delete'),
    'community/notifications/read': ('GET', '/community/notifications/read'),
    'community/notifications/unread-count': ('GET', '/community/notifications/unread-count'),
    'community/posts': ('GET', '/community/posts'),
    'community/posts/bookmark': ('POST', '/community/posts/bookmark'),
    'community/posts/detail': ('GET', '/community/posts/detail'),
    'community/posts/like': ('POST', '/community/posts/like'),
    'community/posts/moderate': ('POST', '/community/posts/moderate'),
    'community/posts/report': ('POST', '/community/posts/report'),
    'community/profile/lock': ('POST', '/community/profile/lock'),
    'community/profile/nickname/random': ('GET', '/community/profile/nickname/random'),
    'consent': ('GET', '/consent'),
    'cs/group/restrict-owner-and-delete-group': ('POST', '/cs/group/restrict-owner-and-delete-group'),
    'cs/group/restrict-owner-and-warn-group': ('POST', '/cs/group/restrict-owner-and-warn-group'),
    'cs/group/warn-owner-and-group': ('POST', '/cs/group/warn-owner-and-group'),
    'csat': ('GET', '/csat'),
    'cse': ('GET', '/cse'),
    'dDay': ('GET', '/dDay'),
    'dDay/details': ('GET', '/dDay/details'),
    'dDay/details/post/read': ('GET', '/dDay/details/post/read'),
    'dDay/view': ('GET', '/dDay/view'),
    'deco': ('GET', '/deco'),
    'detail/': ('GET', '/detail/'),
    'detail/:bookId': ('GET', '/detail/:bookId'),
    'download': ('GET', '/download'),
    'emoticon/': ('GET', '/emoticon/'),
    'exam': ('GET', '/exam'),
    'exam/csat': ('GET', '/exam/csat'),
    'exam/cse': ('GET', '/exam/cse'),
    'exam/select': ('GET', '/exam/select'),
    'exam/solve': ('GET', '/exam/solve'),
    'examples/': ('GET', '/examples/'),
    'explanation': ('GET', '/explanation'),
    'faq/list': ('GET', '/faq/list'),
    'file': ('GET', '/file'),
    'files': ('GET', '/files'),
    'find/login': ('POST', '/find/login'),
    'flames/get/': ('GET', '/flames/get/'),
    'flashCard/OCR/camera': ('GET', '/flashCard/OCR/camera'),
    'flashCard/OCR/result': ('GET', '/flashCard/OCR/result'),
    'flashCard/add/excel': ('POST', '/flashCard/add/excel'),
    'flashCard/edit': ('POST', '/flashCard/edit'),
    'flashCard/list/learn': ('GET', '/flashCard/list/learn'),
    'flashCard/main': ('GET', '/flashCard/main'),
    'flashCard/quiz/create': ('POST', '/flashCard/quiz/create'),
    'flashCard/quiz/create/card/select': ('POST', '/flashCard/quiz/create/card/select'),
    'flashCard/quiz/main': ('GET', '/flashCard/quiz/main'),
    'flashCard/quiz/result': ('GET', '/flashCard/quiz/result'),
    'flashCard/swipe/learn': ('GET', '/flashCard/swipe/learn'),
    'flashCard/test': ('GET', '/flashCard/test'),
    'flashcard': ('GET', '/flashcard'),
    'flashcard/': ('GET', '/flashcard/'),
    'flashcard/json/': ('GET', '/flashcard/json/'),
    'folder': ('GET', '/folder'),
    'grade/activity-score': ('GET', '/grade/activity-score'),
    'grade/activity-scores': ('GET', '/grade/activity-scores'),
    'grade/exam': ('GET', '/grade/exam'),
    'grade/exams': ('GET', '/grade/exams'),
    'grade/grade': ('GET', '/grade/grade'),
    'grade/grade-detail': ('GET', '/grade/grade-detail'),
    'grade/grade-details': ('GET', '/grade/grade-details'),
    'grade/grade-profile': ('GET', '/grade/grade-profile'),
    'grade/grade-profiles': ('GET', '/grade/grade-profiles'),
    'grade/grade-sub-types': ('GET', '/grade/grade-sub-types'),
    'grade/grade-types': ('GET', '/grade/grade-types'),
    'grade/grade/etc-subject': ('GET', '/grade/grade/etc-subject'),
    'grade/grades': ('GET', '/grade/grades'),
    'grade/sub-subjects': ('GET', '/grade/sub-subjects'),
    'grade/subjects': ('GET', '/grade/subjects'),
    'grade/univ/search': ('GET', '/grade/univ/search'),
    'group/': ('GET', '/group/'),
    'group/black/add': ('POST', '/group/black/add'),
    'group/black/all': ('GET', '/group/black/all'),
    'group/black/delete': ('POST', '/group/black/delete'),
    'group/cam/make': ('POST', '/group/cam/make'),
    'group/challenge/detail': ('GET', '/group/challenge/detail'),
    'group/challenge/list': ('GET', '/group/challenge/list'),
    'group/challenge/make': ('POST', '/group/challenge/make'),
    'group/challenge/make/date/select': ('POST', '/group/challenge/make/date/select'),
    'group/challenge/make/type/list': ('POST', '/group/challenge/make/type/list'),
    'group/chat': ('GET', '/group/chat'),
    'group/check-password': ('POST', '/group/check-password'),
    'group/delete': ('POST', '/group/delete'),
    'group/detail': ('GET', '/group/detail'),
    'group/flashcardmission/create': ('POST', '/group/flashcardmission/create'),
    'group/flashcardmission/main': ('GET', '/group/flashcardmission/main'),
    'group/get-group': ('GET', '/group/get-group'),
    'group/group-user': ('GET', '/group/group-user'),
    'group/group-user/join-info': ('POST', '/group/group-user/join-info'),
    'group/group-user/join/approve-or-reject': ('POST', '/group/group-user/join/approve-or-reject'),
    'group/group/join/info': ('POST', '/group/group/join/info'),
    'group/groups/chat-badges': ('GET', '/group/groups/chat-badges'),
    'group/groups/v2': ('GET', '/group/groups/v2'),
    'group/info/edit': ('POST', '/group/info/edit'),
    'group/join/academy-consent': ('POST', '/group/join/academy-consent'),
    'group/join/step1': ('POST', '/group/join/step1'),
    'group/join/step2': ('POST', '/group/join/step2'),
    'group/join/type/setting': ('POST', '/group/join/type/setting'),
    'group/join/v2': ('POST', '/group/join/v2'),
    'group/join/webtoon': ('POST', '/group/join/webtoon'),
    'group/kick-out': ('POST', '/group/kick-out'),
    'group/leave': ('POST', '/group/leave'),
    'group/legacy/post': ('GET', '/group/legacy/post'),
    'group/list-attendance-2': ('GET', '/group/list-attendance-2'),
    'group/list-cam-2': ('GET', '/group/list-cam-2'),
    'group/list-mission-2': ('GET', '/group/list-mission-2'),
    'group/list-new-2': ('GET', '/group/list-new-2'),
    'group/list-owner-2': ('GET', '/group/list-owner-2'),
    'group/list-time-2': ('GET', '/group/list-time-2'),
    'group/list/search-2': ('GET', '/group/list/search-2'),
    'group/make': ('POST', '/group/make'),
    'group/make/title/validate': ('POST', '/group/make/title/validate'),
    'group/make/v2': ('POST', '/group/make/v2'),
    'group/make2': ('GET', '/group/make2'),
    'group/make3': ('GET', '/group/make3'),
    'group/make4': ('GET', '/group/make4'),
    'group/make5': ('GET', '/group/make5'),
    'group/message': ('GET', '/group/message'),
    'group/message/update': ('POST', '/group/message/update'),
    'group/messages': ('GET', '/group/messages'),
    'group/meta': ('GET', '/group/meta'),
    'group/mission': ('GET', '/group/mission'),
    'group/mission/list': ('GET', '/group/mission/list'),
    'group/mission/past/rank': ('GET', '/group/mission/past/rank'),
    'group/mission/past/timebook': ('GET', '/group/mission/past/timebook'),
    'group/mission/proof': ('GET', '/group/mission/proof'),
    'group/mission/range/proofs': ('GET', '/group/mission/range/proofs'),
    'group/mission/rank': ('GET', '/group/mission/rank'),
    'group/mission/user/proofs': ('GET', '/group/mission/user/proofs'),
    'group/nickname/rule/setting': ('GET', '/group/nickname/rule/setting'),
    'group/notice': ('GET', '/group/notice'),
    'group/notice/read': ('GET', '/group/notice/read'),
    'group/notification': ('GET', '/group/notification'),
    'group/order': ('POST', '/group/order'),
    'group/photomission/create': ('POST', '/group/photomission/create'),
    'group/photomission/prove': ('POST', '/group/photomission/prove'),
    'group/post': ('GET', '/group/post'),
    'group/post/report': ('POST', '/group/post/report'),
    'group/post/vote': ('POST', '/group/post/vote'),
    'group/post/vote/cam': ('POST', '/group/post/vote/cam'),
    'group/posts': ('GET', '/group/posts'),
    'group/promote': ('GET', '/group/promote'),
    'group/push/notice': ('POST', '/group/push/notice'),
    'group/push/shake': ('POST', '/group/push/shake'),
    'group/push/shake/all': ('POST', '/group/push/shake/all'),
    'group/question/setting': ('GET', '/group/question/setting'),
    'group/quiz/push': ('POST', '/group/quiz/push'),
    'group/school-info/delete': ('POST', '/group/school-info/delete'),
    'group/school-info/save': ('POST', '/group/school-info/save'),
    'group/school-info/time-table/delete': ('POST', '/group/school-info/time-table/delete'),
    'group/school-info/time-table/save': ('POST', '/group/school-info/time-table/save'),
    'group/search': ('GET', '/group/search'),
    'group/search-info/v2': ('GET', '/group/search-info/v2'),
    'group/sync-member-count': ('POST', '/group/sync-member-count'),
    'group/user': ('GET', '/group/user'),
    'group/user/manage': ('POST', '/group/user/manage'),
    'group/user/notice/setup': ('POST', '/group/user/notice/setup'),
    'group/user/order': ('POST', '/group/user/order'),
    'group/waiting/member': ('GET', '/group/waiting/member'),
    'group/waiting/member/reject/reason': ('GET', '/group/waiting/member/reject/reason'),
    'group/warn': ('POST', '/group/warn'),
    'group/warn/cancel': ('POST', '/group/warn/cancel'),
    'group/webtoon/cookie': ('GET', '/group/webtoon/cookie'),
    'group/webtoon/join': ('POST', '/group/webtoon/join'),
    'group/webtoon/leave': ('POST', '/group/webtoon/leave'),
    'group/webtoon/my-study': ('GET', '/group/webtoon/my-study'),
    'group/webtoon/promo': ('GET', '/group/webtoon/promo'),
    'group/webtoon/studies': ('GET', '/group/webtoon/studies'),
    'group/webtoon/users': ('GET', '/group/webtoon/users'),
    'health': ('GET', '/health'),
    'home/allowedAppsIOS': ('GET', '/home/allowedAppsIOS'),
    'home/blockApps': ('GET', '/home/blockApps'),
    'home/permissions': ('GET', '/home/permissions'),
    'home/reserveBlockApps': ('GET', '/home/reserveBlockApps'),
    'home/scheduler': ('GET', '/home/scheduler'),
    'home/scheduler/timetable/setup': ('POST', '/home/scheduler/timetable/setup'),
    'home/theme': ('GET', '/home/theme'),
    'hub/': ('GET', '/hub/'),
    'images': ('GET', '/images'),
    'img': ('GET', '/img'),
    'insight': ('GET', '/insight'),
    'intro': ('GET', '/intro'),
    'languages': ('GET', '/languages'),
    'like/': ('POST', '/like/'),
    'liked_music_play_list': ('GET', '/liked_music_play_list'),
    'logs/': ('GET', '/logs/'),
    'logs/calendar/home': ('GET', '/logs/calendar/home'),
    'logs/calendar/todos': ('GET', '/logs/calendar/todos'),
    'logs/category/member/ranks': ('GET', '/logs/category/member/ranks'),
    'logs/challenge-group-member/today': ('POST', '/logs/challenge-group-member/today'),
    'logs/day': ('GET', '/logs/day'),
    'logs/day/closing-log': ('GET', '/logs/day/closing-log'),
    'logs/day/closing-logs': ('GET', '/logs/day/closing-logs'),
    'logs/group-member/today': ('POST', '/logs/group-member/today'),
    'logs/group/attendances': ('GET', '/logs/group/attendances'),
    'logs/group/member/dialog/v3': ('GET', '/logs/group/member/dialog/v3'),
    'logs/group/member/ranks': ('GET', '/logs/group/member/ranks'),
    'logs/group/members': ('GET', '/logs/group/members'),
    'logs/group/members/v2': ('GET', '/logs/group/members/v2'),
    'logs/my-category-cam-rank': ('GET', '/logs/my-category-cam-rank'),
    'logs/my-category-rank': ('GET', '/logs/my-category-rank'),
    'logs/range/days': ('GET', '/logs/range/days'),
    'logs/school/member/ranks': ('GET', '/logs/school/member/ranks'),
    'logs/v70701/group/attendances': ('GET', '/logs/v70701/group/attendances'),
    'logs/v70701/group/challenge-ranks': ('GET', '/logs/v70701/group/challenge-ranks'),
    'main': ('GET', '/main'),
    'message': ('GET', '/message'),
    'messages': ('GET', '/messages'),
    'messages/': ('GET', '/messages/'),
    'mission/': ('GET', '/mission/'),
    'mission/challenge/common/logs': ('GET', '/mission/challenge/common/logs'),
    'mission/challenge/group/daily-logs': ('GET', '/mission/challenge/group/daily-logs'),
    'mission/challenge/logs/delete-batch': ('POST', '/mission/challenge/logs/delete-batch'),
    'mission/challenge/logs/rest': ('GET', '/mission/challenge/logs/rest'),
    'mission/challenge/logs/sleep': ('GET', '/mission/challenge/logs/sleep'),
    'mission/challenge/logs/update-batch': ('POST', '/mission/challenge/logs/update-batch'),
    'mission/challenge/ranking/daily-logs': ('GET', '/mission/challenge/ranking/daily-logs'),
    'mission/challenge/ranking/monthly-logs': ('GET', '/mission/challenge/ranking/monthly-logs'),
    'mission/challenge/ranking/weekly-logs': ('GET', '/mission/challenge/ranking/weekly-logs'),
    'mission/challenge/rest': ('GET', '/mission/challenge/rest'),
    'mission/challenge/review/delete': ('POST', '/mission/challenge/review/delete'),
    'mission/challenge/review/rest': ('GET', '/mission/challenge/review/rest'),
    'mission/challenge/reviews': ('GET', '/mission/challenge/reviews'),
    'mission/challenge/user/logs': ('GET', '/mission/challenge/user/logs'),
    'mission/challenge/user/rest': ('GET', '/mission/challenge/user/rest'),
    'mission/challenge/user/status': ('GET', '/mission/challenge/user/status'),
    'mission/challenge/users': ('GET', '/mission/challenge/users'),
    'mission/challenge/v2/daily-planner/logs': ('GET', '/mission/challenge/v2/daily-planner/logs'),
    'mission/challenges': ('GET', '/mission/challenges'),
    'mission/challenges/ypt': ('GET', '/mission/challenges/ypt'),
    'mission/example/': ('GET', '/mission/example/'),
    'mission/push/remind': ('POST', '/mission/push/remind'),
    'mission/push/remind/all': ('POST', '/mission/push/remind/all'),
    'music': ('GET', '/music'),
    'music-que': ('GET', '/music-que'),
    'music-que/delete-failed': ('POST', '/music-que/delete-failed'),
    'music-que/to-music': ('POST', '/music-que/to-music'),
    'music-ques': ('GET', '/music-ques'),
    'music/comment': ('GET', '/music/comment'),
    'music/comment/like': ('POST', '/music/comment/like'),
    'music/comment/sub-comment': ('GET', '/music/comment/sub-comment'),
    'music/comment/sub-comments': ('GET', '/music/comment/sub-comments'),
    'music/comments': ('GET', '/music/comments'),
    'music/like': ('POST', '/music/like'),
    'music/play-count': ('GET', '/music/play-count'),
    'music/ranks': ('GET', '/music/ranks'),
    'music/sub-comment/like': ('POST', '/music/sub-comment/like'),
    'music/user/likes': ('GET', '/music/user/likes'),
    'music_comment': ('GET', '/music_comment'),
    'music_labs': ('GET', '/music_labs'),
    'music_play_list': ('GET', '/music_play_list'),
    'musics': ('GET', '/musics'),
    'musics/': ('GET', '/musics/'),
    'musics/recent': ('GET', '/musics/recent'),
    'musics/user/like': ('POST', '/musics/user/like'),
    'my_music_list': ('GET', '/my_music_list'),
    'naver/webtoon/': ('GET', '/naver/webtoon/'),
    'nickname': ('GET', '/nickname'),
    'notice/': ('GET', '/notice/'),
    'notice/list': ('GET', '/notice/list'),
    'notification/user': ('GET', '/notification/user'),
    'oauth/authorize': ('POST', '/oauth/authorize'),
    'oauth/token': ('POST', '/oauth/token'),
    'pallo/': ('GET', '/pallo/'),
    'payment/iam/auth': ('GET', '/payment/iam/auth'),
    'payment/point': ('GET', '/payment/point'),
    'payment/point/history': ('GET', '/payment/point/history'),
    'payment/purchase/card': ('POST', '/payment/purchase/card'),
    'payment/purchase/point': ('POST', '/payment/purchase/point'),
    'payment/purchase/premium': ('POST', '/payment/purchase/premium'),
    'payment/reward/video/show': ('GET', '/payment/reward/video/show'),
    'photos': ('GET', '/photos'),
    'planner': ('GET', '/planner'),
    'planner/bookshelf': ('GET', '/planner/bookshelf'),
    'planner/capture': ('POST', '/planner/capture'),
    'planner/edit/logs': ('POST', '/planner/edit/logs'),
    'planner/event/create': ('POST', '/planner/event/create'),
    'planner/purchase': ('POST', '/planner/purchase'),
    'planner/school/event/hide/keywords': ('GET', '/planner/school/event/hide/keywords'),
    'planner/stuff': ('GET', '/planner/stuff'),
    'planner/subject/list': ('GET', '/planner/subject/list'),
    'planner/themes': ('GET', '/planner/themes'),
    'planner/timeline/editor': ('GET', '/planner/timeline/editor'),
    'planner/user/calendar/select': ('GET', '/planner/user/calendar/select'),
    'planner/user/calendar/settings': ('GET', '/planner/user/calendar/settings'),
    'play_list_comment': ('GET', '/play_list_comment'),
    'playlist': ('GET', '/playlist'),
    'playlist/comment': ('GET', '/playlist/comment'),
    'playlist/comment/like': ('POST', '/playlist/comment/like'),
    'playlist/comment/sub-comment': ('GET', '/playlist/comment/sub-comment'),
    'playlist/comment/sub-comment/like': ('POST', '/playlist/comment/sub-comment/like'),
    'playlist/comment/sub-comments': ('GET', '/playlist/comment/sub-comments'),
    'playlist/comments': ('GET', '/playlist/comments'),
    'playlist/music': ('GET', '/playlist/music'),
    'playlist/musics': ('GET', '/playlist/musics'),
    'playlist/order': ('POST', '/playlist/order'),
    'playlist/play': ('GET', '/playlist/play'),
    'playlist/share': ('GET', '/playlist/share'),
    'playlists': ('GET', '/playlists'),
    'playlists/recent': ('GET', '/playlists/recent'),
    'post/': ('GET', '/post/'),
    'post/post': ('GET', '/post/post'),
    'post/post/comment': ('GET', '/post/post/comment'),
    'post/post/comment/sub-comment': ('GET', '/post/post/comment/sub-comment'),
    'post/post/comment/sub-comments': ('GET', '/post/post/comment/sub-comments'),
    'post/post/comments': ('GET', '/post/post/comments'),
    'post/post/readers': ('GET', '/post/post/readers'),
    'post/posts': ('GET', '/post/posts'),
    'post/user/like': ('POST', '/post/user/like'),
    'post/vote': ('POST', '/post/vote'),
    'post/vote/vote-result': ('POST', '/post/vote/vote-result'),
    'posts/': ('GET', '/posts/'),
    'premium': ('GET', '/premium'),
    'premiumIntro': ('GET', '/premiumIntro'),
    'present': ('POST', '/present'),
    'preview/': ('GET', '/preview/'),
    'preview/:bookId': ('GET', '/preview/:bookId'),
    'profile': ('GET', '/profile'),
    'profile/edit': ('POST', '/profile/edit'),
    'profile/settings': ('GET', '/profile/settings'),
    'profile_catalog': ('GET', '/profile_catalog'),
    'profile_remote_assets': ('GET', '/profile_remote_assets'),
    'promote/': ('GET', '/promote/'),
    'proof': ('GET', '/proof'),
    'proof/': ('GET', '/proof/'),
    'push/messages': ('POST', '/push/messages'),
    'pyxis-api/1/seat-rooms': ('GET', '/pyxis-api/1/seat-rooms'),
    'rank': ('GET', '/rank'),
    'reaction': ('GET', '/reaction'),
    'read': ('GET', '/read'),
    'refund': ('POST', '/refund'),
    'relstats/available': ('GET', '/relstats/available'),
    'relstats/countries': ('GET', '/relstats/countries'),
    'relstats/now': ('GET', '/relstats/now'),
    'relstats/stats': ('GET', '/relstats/stats'),
    'reoprt/mid/activity': ('GET', '/reoprt/mid/activity'),
    'report/exam/profile/setting': ('POST', '/report/exam/profile/setting'),
    'report/examination': ('POST', '/report/examination'),
    'report/examination/goal': ('POST', '/report/examination/goal'),
    'report/examination/goal/result/regit': ('POST', '/report/examination/goal/result/regit'),
    'report/general/etc/setting': ('POST', '/report/general/etc/setting'),
    'report/general/examination/goal': ('POST', '/report/general/examination/goal'),
    'report/general/examination/grade/regit': ('POST', '/report/general/examination/grade/regit'),
    'report/general/main': ('POST', '/report/general/main'),
    'report/grade/semester': ('POST', '/report/grade/semester'),
    'report/grade/subject': ('POST', '/report/grade/subject'),
    'report/group': ('POST', '/report/group'),
    'report/main': ('POST', '/report/main'),
    'report/mid/main': ('POST', '/report/mid/main'),
    'report/mid/profile/setting': ('POST', '/report/mid/profile/setting'),
    'report/mid/semester/grade': ('POST', '/report/mid/semester/grade'),
    'report/mid/semester/grade/detail': ('POST', '/report/mid/semester/grade/detail'),
    'report/nickname': ('POST', '/report/nickname'),
    'report/profile': ('POST', '/report/profile'),
    'report/profile/add': ('POST', '/report/profile/add'),
    'report/profile/add/etc': ('POST', '/report/profile/add/etc'),
    'report/profile/add/official': ('POST', '/report/profile/add/official'),
    'report/profile/add/second': ('POST', '/report/profile/add/second'),
    'report/profile/add/univ': ('POST', '/report/profile/add/univ'),
    'report/setting': ('POST', '/report/setting'),
    'report/status-msg': ('POST', '/report/status-msg'),
    'report/univ/main': ('POST', '/report/univ/main'),
    'report/univ/setting': ('POST', '/report/univ/setting'),
    'reset-password': ('POST', '/reset-password'),
    'rest': ('GET', '/rest'),
    'rest/add': ('POST', '/rest/add'),
    'rest/delete': ('POST', '/rest/delete'),
    'rest/edit': ('POST', '/rest/edit'),
    'rest/record': ('POST', '/rest/record'),
    'rest/tags/edit': ('POST', '/rest/tags/edit'),
    'round': ('GET', '/round'),
    'round/': ('GET', '/round/'),
    'round/new': ('GET', '/round/new'),
    'round/new/': ('GET', '/round/new/'),
    'save/': ('POST', '/save/'),
    'sc.v2/': ('GET', '/sc.v2/'),
    'scheduler/calendar': ('GET', '/scheduler/calendar'),
    'scheduler/day-off': ('POST', '/scheduler/day-off'),
    'scheduler/day-on': ('POST', '/scheduler/day-on'),
    'scheduler/event': ('GET', '/scheduler/event'),
    'scheduler/event/batch': ('POST', '/scheduler/event/batch'),
    'scheduler/v2/day-off': ('POST', '/scheduler/v2/day-off'),
    'scheduler/v2/day-on': ('POST', '/scheduler/v2/day-on'),
    'school': ('GET', '/school'),
    'school-add-step': ('GET', '/school-add-step'),
    'school/choice': ('POST', '/school/choice'),
    'school/edit/timeTable': ('POST', '/school/edit/timeTable'),
    'school/education-code/register': ('POST', '/school/education-code/register'),
    'school/education-code/unregister': ('POST', '/school/education-code/unregister'),
    'school/invite': ('POST', '/school/invite'),
    'school/meal': ('GET', '/school/meal'),
    'school/rank': ('GET', '/school/rank'),
    'school/rank/detail': ('GET', '/school/rank/detail'),
    'school/ranking': ('GET', '/school/ranking'),
    'school/rankings': ('GET', '/school/rankings'),
    'school/region/save': ('POST', '/school/region/save'),
    'school/schedule/calendar': ('GET', '/school/schedule/calendar'),
    'school/search': ('GET', '/school/search'),
    'school/study': ('GET', '/school/study'),
    'school/univ/delete': ('POST', '/school/univ/delete'),
    'school/univ/members': ('GET', '/school/univ/members'),
    'school/univ/save': ('POST', '/school/univ/save'),
    'school/univ/schedule': ('GET', '/school/univ/schedule'),
    'school/univ/search': ('GET', '/school/univ/search'),
    'select': ('GET', '/select'),
    'setting': ('GET', '/setting'),
    'setting/category': ('GET', '/setting/category'),
    'setting/check/password': ('GET', '/setting/check/password'),
    'setting/country': ('GET', '/setting/country'),
    'setting/font/change': ('POST', '/setting/font/change'),
    'setting/language': ('GET', '/setting/language'),
    'setting/nickname': ('GET', '/setting/nickname'),
    'setting/profile': ('GET', '/setting/profile'),
    'setting/reset/password': ('POST', '/setting/reset/password'),
    'setting/studyphone': ('GET', '/setting/studyphone'),
    'setting/theme/custom': ('GET', '/setting/theme/custom'),
    'setting/unRegister': ('POST', '/setting/unRegister'),
    'signIn': ('POST', '/signIn'),
    'signIn/term': ('POST', '/signIn/term'),
    'signUp': ('POST', '/signUp'),
    'signUp/email': ('POST', '/signUp/email'),
    'smart': ('GET', '/smart'),
    'solve': ('GET', '/solve'),
    'sticker': ('GET', '/sticker'),
    'sticker/': ('GET', '/sticker/'),
    'sticker/comments': ('GET', '/sticker/comments'),
    'sticker/likes': ('GET', '/sticker/likes'),
    'store/flame': ('GET', '/store/flame'),
    'store/flame/dialog': ('GET', '/store/flame/dialog'),
    'store/studicon': ('GET', '/store/studicon'),
    'store/studicon/store': ('GET', '/store/studicon/store'),
    'studicon': ('GET', '/studicon'),
    'studicon/apply/category': ('POST', '/studicon/apply/category'),
    'studicon/apply/school': ('POST', '/studicon/apply/school'),
    'studicon/list/famous': ('GET', '/studicon/list/famous'),
    'studicon/list/new': ('GET', '/studicon/list/new'),
    'studicon/list/search': ('GET', '/studicon/list/search'),
    'studicon/list/tag': ('GET', '/studicon/list/tag'),
    'studicon/list/wish': ('GET', '/studicon/list/wish'),
    'studicon/my/list': ('GET', '/studicon/my/list'),
    'studicon/present': ('POST', '/studicon/present'),
    'studicon/present/log/receive': ('POST', '/studicon/present/log/receive'),
    'studicon/present/log/send': ('POST', '/studicon/present/log/send'),
    'studicon/present/refund': ('POST', '/studicon/present/refund'),
    'studicon/purchase': ('POST', '/studicon/purchase'),
    'studicon/refund': ('POST', '/studicon/refund'),
    'study/add': ('POST', '/study/add'),
    'study/app/start': ('POST', '/study/app/start'),
    'study/app/stop': ('POST', '/study/app/stop'),
    'study/cam-ms': ('GET', '/study/cam-ms'),
    'study/delete': ('POST', '/study/delete'),
    'study/edit': ('POST', '/study/edit'),
    'study/generator/add': ('POST', '/study/generator/add'),
    'study/generator/delete': ('POST', '/study/generator/delete'),
    'study/generator/edit': ('POST', '/study/generator/edit'),
    'study/planner/finish': ('POST', '/study/planner/finish'),
    'study/start': ('POST', '/study/start'),
    'study/stop': ('POST', '/study/stop'),
    'study/study-plan/rest': ('GET', '/study/study-plan/rest'),
    'study/study-plan/update-order': ('POST', '/study/study-plan/update-order'),
    'study/sync-offline-data': ('POST', '/study/sync-offline-data'),
    'study/task/delete': ('POST', '/study/task/delete'),
    'study/task/edit': ('POST', '/study/task/edit'),
    'study/task/make': ('POST', '/study/task/make'),
    'study/todo/statistics/main': ('GET', '/study/todo/statistics/main'),
    'study/white-noise/all': ('GET', '/study/white-noise/all'),
    'studyphone/link': ('GET', '/studyphone/link'),
    'studyphone/link/code': ('GET', '/studyphone/link/code'),
    'studyphone/link/status': ('GET', '/studyphone/link/status'),
    'sub-comments': ('GET', '/sub-comments'),
    'support/jwt-login': ('GET', '/support/jwt-login'),
    'tablet/page-catalog': ('GET', '/tablet/page-catalog'),
    'tablet/stickers': ('GET', '/tablet/stickers'),
    'terms': ('GET', '/terms'),
    'theme': ('GET', '/theme'),
    'theme/': ('GET', '/theme/'),
    'theme/detail/': ('GET', '/theme/detail/'),
    'theme/detail/:themeId': ('GET', '/theme/detail/:themeId'),
    'theme/make/custom/home': ('POST', '/theme/make/custom/home'),
    'theme/make/preview': ('POST', '/theme/make/preview'),
    'theme/my/': ('GET', '/theme/my/'),
    'themes/': ('GET', '/themes/'),
    'themes/catalog/': ('GET', '/themes/catalog/'),
    'ticket/': ('GET', '/ticket/'),
    'ticket/reduce/': ('POST', '/ticket/reduce/'),
    'timelapse': ('GET', '/timelapse'),
    'timelapse/': ('GET', '/timelapse/'),
    'timelapse/camera/preview': ('GET', '/timelapse/camera/preview'),
    'timelapse/comment': ('GET', '/timelapse/comment'),
    'timelapse/comment/like': ('POST', '/timelapse/comment/like'),
    'timelapse/comment/sub-comment': ('GET', '/timelapse/comment/sub-comment'),
    'timelapse/comment/sub-comments': ('GET', '/timelapse/comment/sub-comments'),
    'timelapse/comments': ('GET', '/timelapse/comments'),
    'timelapse/day/rank/more': ('GET', '/timelapse/day/rank/more'),
    'timelapse/edit': ('POST', '/timelapse/edit'),
    'timelapse/intro': ('GET', '/timelapse/intro'),
    'timelapse/like': ('POST', '/timelapse/like'),
    'timelapse/main': ('GET', '/timelapse/main'),
    'timelapse/my': ('GET', '/timelapse/my'),
    'timelapse/post/comment': ('GET', '/timelapse/post/comment'),
    'timelapse/post/edit': ('POST', '/timelapse/post/edit'),
    'timelapse/post/shorts': ('GET', '/timelapse/post/shorts'),
    'timelapse/read': ('GET', '/timelapse/read'),
    'timelapse/sub-comment/like': ('POST', '/timelapse/sub-comment/like'),
    'timelapse/upload': ('POST', '/timelapse/upload'),
    'timelapse/user/likes': ('GET', '/timelapse/user/likes'),
    'timelapse/user/more': ('GET', '/timelapse/user/more'),
    'timelapses': ('GET', '/timelapses'),
    'timetable/detail/v70630': ('GET', '/timetable/detail/v70630'),
    'timetable/exceptions': ('GET', '/timetable/exceptions'),
    'timetable/timetables': ('GET', '/timetable/timetables'),
    'timetable/v70630': ('GET', '/timetable/v70630'),
    'token': ('POST', '/token'),
    'tokens': ('GET', '/tokens'),
    'user/api-jwt-auth/': ('GET', '/user/api-jwt-auth/'),
    'user/callback/sign-in-with-apple': ('POST', '/user/callback/sign-in-with-apple'),
    'user/check-password': ('POST', '/user/check-password'),
    'user/d-day/create': ('POST', '/user/d-day/create'),
    'user/d-day/delete': ('POST', '/user/d-day/delete'),
    'user/d-day/edit': ('POST', '/user/d-day/edit'),
    'user/d-day/get': ('GET', '/user/d-day/get'),
    'user/detail': ('GET', '/user/detail'),
    'user/disconnect-naver': ('POST', '/user/disconnect-naver'),
    'user/exist-username': ('GET', '/user/exist-username'),
    'user/find-email': ('GET', '/user/find-email'),
    'user/firebase/custom-token': ('GET', '/user/firebase/custom-token'),
    'user/guardian/check': ('GET', '/user/guardian/check'),
    'user/logout': ('POST', '/user/logout'),
    'user/nickname/change': ('POST', '/user/nickname/change'),
    'user/notifications': ('GET', '/user/notifications'),
    'user/profile': ('GET', '/user/profile'),
    'user/push-token': ('POST', '/user/push-token'),
    'user/read-notice': ('POST', '/user/read-notice'),
    'user/reset-password-jwt': ('POST', '/user/reset-password-jwt'),
    'user/schedule': ('GET', '/user/schedule'),
    'user/schedule/delete': ('POST', '/user/schedule/delete'),
    'user/shake/change': ('POST', '/user/shake/change'),
    'user/sign-in-jwt': ('POST', '/user/sign-in-jwt'),
    'user/social/sign-up-jwt': ('POST', '/user/social/sign-up-jwt'),
    'user/splash-login': ('GET', '/user/splash-login'),
    'user/status-msg': ('GET', '/user/status-msg'),
    'user/status_msg/change': ('POST', '/user/status_msg/change'),
    'user/subject/archive/change': ('POST', '/user/subject/archive/change'),
    'user/subject/create': ('POST', '/user/subject/create'),
    'user/subject/edit': ('POST', '/user/subject/edit'),
    'user/subject/hard-delete': ('POST', '/user/subject/hard-delete'),
    'user/subject/order/change': ('POST', '/user/subject/order/change'),
    'user/unregister': ('POST', '/user/unregister'),
    'user/v2/cache': ('GET', '/user/v2/cache'),
    'user/v2/create-email-account': ('POST', '/user/v2/create-email-account'),
    'user/v2/reload/info': ('GET', '/user/v2/reload/info'),
    'user/v2/reset-password': ('POST', '/user/v2/reset-password'),
    'user/v2/send-password-reset-code': ('POST', '/user/v2/send-password-reset-code'),
    'user/v2/send-signup-code': ('POST', '/user/v2/send-signup-code'),
    'user/v2/splash-login': ('GET', '/user/v2/splash-login'),
    'user/v2/verify-code': ('POST', '/user/v2/verify-code'),
    'v2/user/me': ('GET', '/v2/user/me'),
    'vote/': ('POST', '/vote/'),
    'votes/': ('GET', '/votes/'),
    'watch/sync-data': ('POST', '/watch/sync-data'),
    'webs/allowed-category-webs': ('GET', '/webs/allowed-category-webs'),
    'whisper': ('POST', '/whisper'),
    'widget/calendar/large': ('GET', '/widget/calendar/large'),
    'widget/calendar/small': ('GET', '/widget/calendar/small'),
    'widget/group/members/large': ('GET', '/widget/group/members/large'),
    'widget/log/day-week-month': ('GET', '/widget/log/day-week-month'),
    'widget/subjects-sm': ('GET', '/widget/subjects-sm'),
}


def _clean_token(raw: str | None) -> str:
    if not raw:
        return ""
    return _JWT_PREFIX_RE.sub("", raw.strip()).strip()


def _load_session(path: Path | str) -> dict[str, Any]:
    try:
        raw = Path(path).expanduser().read_text(encoding="utf-8")
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (OSError, ValueError):
        return {}


def _resolve_token(jwt_override: str | None, session_file: Path | str) -> str:
    cleaned = _clean_token(jwt_override)
    if cleaned:
        return cleaned
    saved = _load_session(session_file)
    for key in ("accessToken", "access_token", "token", "jwt"):
        val = saved.get(key)
        if isinstance(val, str):
            tok = _clean_token(val)
            if tok:
                return tok
    return ""


def _resolve_base_url(region: str, api_base: str | None) -> str:
    if api_base and api_base.strip():
        return api_base.strip().rstrip("/")
    return REGION_URLS[region]


def _ypt_today_date() -> str:
    return datetime.fromtimestamp(time.time() - 5 * 3600).strftime("%Y-%m-%d")


def _read_body_arg(body: str | None) -> str | None:
    if body is None:
        return None
    if body == "-":
        return sys.stdin.read()
    if body.startswith("@"):
        return Path(body[1:]).expanduser().read_text(encoding="utf-8")
    return body


def _parse_kv(items: list[str], flag: str) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for item in items:
        if "=" not in item:
            raise ValueError(f"Expected KEY=VAL for {flag}, got: {item!r}")
        k, v = item.split("=", 1)
        pairs.append((k, v))
    return pairs


def _apply_path_and_query(
    path: str,
    *,
    params: list[tuple[str, str]] | None = None,
    suffix: str | None = None,
    query: list[tuple[str, str]] | None = None,
) -> str:
    out = path
    for k, v in params or ():
        out = out.replace(f":{k}", urllib.parse.quote(v, safe=""))
    if suffix:
        out = f"{out.rstrip("/")}/{suffix.lstrip("/")}"
    if query:
        qs = urllib.parse.urlencode(query, doseq=True)
        sep = "&" if "?" in out else "?"
        out = f"{out}{sep}{qs}"
    return out


def _positive_int(raw: str) -> int:
    try:
        val = int(str(raw).strip())
    except ValueError as exc:
        raise ValueError(f"Invalid positive integer ID: {raw!r}") from exc
    if val <= 0:
        raise ValueError(f"Invalid positive integer ID: {raw!r}")
    return val


def raw_request(
    method: str,
    url: str,
    *,
    token: str | None = None,
    body: str | None = None,
    timeout: float = 15.0,
) -> tuple[int, str]:
    """Send an HTTP request and return (status_code, exact_raw_response_body)."""
    upper_method = method.upper()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Cache-Control": "no-cache",
    }
    if token:
        headers["Authorization"] = f"JWT {token}"
    if body is None and upper_method == "POST":
        body = "{}"
    data = body.encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=upper_method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = int(resp.getcode() or 200)
            raw = resp.read().decode("utf-8", errors="replace")
            return status, raw
    except urllib.error.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", errors="replace")
        except Exception:
            raw = ""
        finally:
            exc.close()
        return int(exc.code), raw
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(str(exc)) from exc


def _write_raw(text: str, stream: Any) -> None:
    stream.write(text)
    if text and not text.endswith("\n"):
        stream.write("\n")
    stream.flush()


def _build_global_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="poc.py",
        description=(
            f"Minimal YPT API CLI returning exact unparsed response bodies. "
            f"Supports convenience subcommands and all {len(API_ENTRIES)} ypt-reverse "
            f"API entries invoked directly by path (e.g. `poc.py v2/user/me`)."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Convenience subcommands:\n"
            "  totals              GET  /widget/log/day-week-month\n"
            "  subjects            GET  /widget/subjects-sm\n"
            "  day-log             GET  /logs/day?date=YYYY-MM-DD\n"
            "  start <subject>     POST /study/start\n"
            "  stop <subject>      POST /study/stop\n"
            "  groups              GET  /group/groups/v2\n"
            "  room <group_id>     POST /logs/group-member/today\n"
            "  room-v2 <group_id>  GET  /logs/group/members/v2?groupID=<id>\n"
            "  calendar-large      GET  /widget/calendar/large\n"
            "  calendar-small      GET  /widget/calendar/small\n"
            "  room-large <gid>    GET  /widget/group/members/large\n"
            "  category-ranks      GET  /logs/category/member/ranks\n"
            "  challenge-room <id> POST /logs/challenge-group-member/today\n"
            "  rest-record         POST /rest/record\n"
            "  watch-sync          POST /watch/sync-data\n"
            "  raw <M> <PATH>      Arbitrary METHOD PATH passthrough\n"
            "  auth [token]        Verify JWT (arg or stdin) & save session.json\n"
            "  adb                 Import JWT from Android device via adb_auth.py\n"
            "  list [filter]       List all registered ypt-reverse API entries\n\n"
            "Direct route invocation examples:\n"
            "  poc.py v2/user/me\n"
            "  poc.py /community/posts -q limit=20\n"
            "  poc.py theme/detail/:themeId -p themeId=42\n"
            "  poc.py ai/user-api-key/ --suffix reissue -X POST\n"
            "  poc.py health --no-auth"
        ),
    )
    parser.add_argument("--region", choices=("global", "china"), default="global")
    parser.add_argument("--api-base", default=None, help="Override API base URL")
    parser.add_argument("--jwt", default=None, help="Override JWT token")
    parser.add_argument(
        "--session-file", default=os.fspath(DEFAULT_SESSION_FILE), help="Path to session.json"
    )
    parser.add_argument("--device-model", default="ypt-poc", help="deviceModel for start/stop")
    parser.add_argument("--timeout", type=float, default=15.0, help="HTTP timeout in seconds")
    return parser


def _split_global_and_sub(argv: list[str]) -> tuple[list[str], list[str]]:
    global_args: list[str] = []
    i = 0
    while i < len(argv):
        tok = argv[i]
        if tok in ("-h", "--help"):
            global_args.append(tok)
            return global_args, argv[i + 1 :]
        if tok in _GLOBAL_VALUE_FLAGS:
            global_args.append(tok)
            if i + 1 < len(argv):
                global_args.append(argv[i + 1])
                i += 2
                continue
            return global_args, []
        if any(tok.startswith(f"{flag}=") for flag in _GLOBAL_VALUE_FLAGS):
            global_args.append(tok)
            i += 1
            continue
        return global_args, argv[i:]
    return global_args, []


def _build_convenience_parser(cmd: str) -> argparse.ArgumentParser | None:
    p = argparse.ArgumentParser(prog=f"poc.py {cmd}")
    if cmd in ("totals", "subjects", "groups"):
        return p
    if cmd == "day-log":
        p.add_argument("--date", default=None, help="Override YYYY-MM-DD date")
        return p
    if cmd in ("start", "stop"):
        p.add_argument("subject")
        return p
    if cmd in ("room", "room-v2", "challenge-room"):
        p.add_argument("group_id")
        return p
    if cmd == "calendar-large":
        p.add_argument("--start-date", required=True)
        p.add_argument("--end-date", required=True)
        p.add_argument("--type", required=True, dest="cal_type")
        p.add_argument("--v", default=None)
        return p
    if cmd == "calendar-small":
        p.add_argument("--type", required=True, dest="cal_type")
        return p
    if cmd == "room-large":
        p.add_argument("group_id")
        p.add_argument("--from", default="", dest="from_val")
        return p
    if cmd == "category-ranks":
        p.add_argument("--page", type=int, default=1)
        p.add_argument("--date", default=None)
        p.add_argument("--category-id", required=True)
        p.add_argument("--country-id", required=True)
        p.add_argument("--type", default="", dest="rank_type")
        return p
    if cmd in ("rest-record", "watch-sync"):
        p.add_argument("-b", "--body", default=None, help="Raw JSON body, @file, or - for stdin")
        return p
    if cmd == "raw":
        p.add_argument("method")
        p.add_argument("path")
        p.add_argument("-b", "--body", default=None, help="Raw JSON body, @file, or - for stdin")
        p.add_argument("--no-auth", action="store_true")
        return p
    if cmd == "auth":
        p.add_argument("token", nargs="?", default=None)
        return p
    if cmd == "adb":
        p.add_argument("--timeout", type=int, default=25, dest="adb_timeout")
        p.add_argument("--no-launch", action="store_true")
        p.add_argument("--serial", default=None)
        return p
    if cmd == "list":
        p.add_argument("filter", nargs="?", default="")
        p.add_argument("--json", action="store_true", dest="as_json")
        return p
    return None


def _build_entry_parser(key: str, default_method: str, path: str) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog=f"poc.py {key}",
        description=f"Default: {default_method} {path} (returns raw unparsed response body).",
    )
    p.add_argument("-X", "--method", default=default_method, help=f"HTTP method (default: {default_method})")
    p.add_argument("-q", "--query", action="append", default=[], metavar="KEY=VAL", help="Query parameter")
    p.add_argument("-p", "--param", action="append", default=[], metavar="KEY=VAL", help="Substitute :param")
    p.add_argument("--suffix", default=None, help="Append path suffix for trailing-/ endpoints")
    p.add_argument("-b", "--body", default=None, help="Raw JSON body, @file, or - for stdin")
    p.add_argument("--no-auth", action="store_true", help="Omit Authorization: JWT header")
    return p


def _resolve_convenience(
    cmd: str, args: argparse.Namespace, device_model: str
) -> tuple[str, str, str | None, bool]:
    if cmd == "totals":
        return "GET", "/widget/log/day-week-month", None, True
    if cmd == "subjects":
        return "GET", "/widget/subjects-sm", None, True
    if cmd == "day-log":
        d = args.date or _ypt_today_date()
        return "GET", _apply_path_and_query("/logs/day", query=[("date", d)]), None, True
    if cmd == "start":
        body = json.dumps({"subject": args.subject, "deviceModel": device_model}, ensure_ascii=False)
        return "POST", "/study/start", body, True
    if cmd == "stop":
        body = json.dumps({"subject": args.subject, "deviceModel": device_model}, ensure_ascii=False)
        return "POST", "/study/stop", body, True
    if cmd == "groups":
        return "GET", "/group/groups/v2", None, True
    if cmd == "room":
        return "POST", "/logs/group-member/today", json.dumps({"id": _positive_int(args.group_id)}), True
    if cmd == "room-v2":
        gid = str(_positive_int(args.group_id))
        return "GET", _apply_path_and_query("/logs/group/members/v2", query=[("groupID", gid)]), None, True
    if cmd == "challenge-room":
        gid = _positive_int(args.group_id)
        return "POST", "/logs/challenge-group-member/today", json.dumps({"id": gid}), True
    if cmd == "calendar-large":
        q = [("startDate", args.start_date), ("endDate", args.end_date), ("type", args.cal_type)]
        if args.v is not None:
            q.append(("v", args.v))
        return "GET", _apply_path_and_query("/widget/calendar/large", query=q), None, True
    if cmd == "calendar-small":
        return "GET", _apply_path_and_query("/widget/calendar/small", query=[("type", args.cal_type)]), None, True
    if cmd == "room-large":
        gid = str(_positive_int(args.group_id))
        return "GET", _apply_path_and_query("/widget/group/members/large", query=[("from", args.from_val), ("groupID", gid)]), None, True
    if cmd == "category-ranks":
        q = [
            ("page", str(args.page)),
            ("date", args.date or _ypt_today_date()),
            ("categoryID", str(args.category_id)),
            ("countryID", str(args.country_id)),
            ("type", args.rank_type),
        ]
        return "GET", _apply_path_and_query("/logs/category/member/ranks", query=q), None, True
    if cmd == "rest-record":
        return "POST", "/rest/record", _read_body_arg(args.body), True
    if cmd == "watch-sync":
        return "POST", "/watch/sync-data", _read_body_arg(args.body), True
    if cmd == "raw":
        path = args.path if args.path.startswith("/") else "/" + args.path
        return args.method.upper(), path, _read_body_arg(args.body), not args.no_auth
    raise ValueError(f"Unknown command: {cmd}")


def _send_and_emit(
    base_url: str,
    method: str,
    path: str,
    *,
    body: str | None,
    auth_required: bool,
    gargs: argparse.Namespace,
) -> int:
    token: str | None = None
    if auth_required:
        token = _resolve_token(gargs.jwt, gargs.session_file)
        if not token:
            sys.stderr.write("Missing JWT token (run 'auth', 'adb', or pass --jwt)\n")
            return 1
    try:
        status, raw_body = raw_request(
            method, f"{base_url}{path}", token=token, body=body, timeout=gargs.timeout
        )
    except RuntimeError as exc:
        sys.stderr.write(f"Network error: {exc}\n")
        return 1
    if 200 <= status < 300:
        _write_raw(raw_body, sys.stdout)
        return 0
    _write_raw(raw_body or f"HTTP {status}", sys.stderr)
    return 1


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    global_argv, sub_argv = _split_global_and_sub(raw_argv)
    gparser = _build_global_parser()
    if not sub_argv or "-h" in global_argv or "--help" in global_argv:
        if "-h" in global_argv or "--help" in global_argv:
            gparser.print_help()
            return 0
        gparser.print_usage(sys.stderr)
        sys.stderr.write("Missing subcommand. Run `poc.py --help` or `poc.py list`.\n")
        return 2

    gargs = gparser.parse_args(global_argv)
    base_url = _resolve_base_url(gargs.region, gargs.api_base)
    cmd = sub_argv[0]
    rest = sub_argv[1:]

    cparser = _build_convenience_parser(cmd)
    if cparser is not None:
        args = cparser.parse_args(rest)
        if cmd == "list":
            flt = args.filter.lower()
            matches = [
                (m, k, p)
                for k, (m, p) in sorted(API_ENTRIES.items())
                if not flt or flt in k.lower() or flt in p.lower() or flt in m.lower()
            ]
            if args.as_json:
                data = [{"method": m, "command": k, "path": p} for m, k, p in matches]
                _write_raw(json.dumps(data, ensure_ascii=False), sys.stdout)
            else:
                for m, k, p in matches:
                    sys.stdout.write(f"{m:<4} {k:<48} {p}\n")
                sys.stdout.write(f"\n({len(matches)} entries)\n")
            return 0
        if cmd == "adb":
            code, payload = import_jwt(
                api_base=base_url,
                session_file=gargs.session_file,
                timeout=args.adb_timeout,
                launch=not args.no_launch,
                serial=args.serial,
            )
            _write_raw(json.dumps(payload, ensure_ascii=False), sys.stdout)
            return code
        if cmd == "auth":
            raw_tok = args.token if args.token is not None else sys.stdin.read()
            token = _clean_token(raw_tok)
            if not token:
                sys.stderr.write("Missing JWT token\n")
                return 1
            try:
                status, body = raw_request(
                    "GET",
                    f"{base_url}/widget/log/day-week-month",
                    token=token,
                    timeout=gargs.timeout,
                )
            except RuntimeError as exc:
                sys.stderr.write(f"Network error: {exc}\n")
                return 1
            if 200 <= status < 300:
                existing = _load_session(gargs.session_file)
                existing.update(
                    {
                        "accessToken": token,
                        "refreshToken": "",
                        "provider": "jwt",
                        "apiBase": base_url,
                    }
                )
                write_session_atomic(gargs.session_file, existing)
                _write_raw(body, sys.stdout)
                return 0
            _write_raw(body or f"HTTP {status}", sys.stderr)
            return 1
        try:
            method, path, body, auth_req = _resolve_convenience(cmd, args, gargs.device_model)
        except (OSError, ValueError) as exc:
            sys.stderr.write(f"{exc}\n")
            return 1
        return _send_and_emit(
            base_url, method, path, body=body, auth_required=auth_req, gargs=gargs
        )

    entry_key = cmd.lstrip("/")
    if entry_key not in API_ENTRIES:
        sys.stderr.write(f"Unknown command or API entry: {cmd!r}. Run `poc.py list`.\n")
        return 1
    default_method, template_path = API_ENTRIES[entry_key]
    eparser = _build_entry_parser(entry_key, default_method, template_path)
    eargs = eparser.parse_args(rest)
    try:
        full_path = _apply_path_and_query(
            template_path,
            params=_parse_kv(eargs.param, "-p/--param"),
            suffix=eargs.suffix,
            query=_parse_kv(eargs.query, "-q/--query"),
        )
        body = _read_body_arg(eargs.body)
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    return _send_and_emit(
        base_url,
        eargs.method.upper(),
        full_path,
        body=body,
        auth_required=not eargs.no_auth,
        gargs=gargs,
    )


if __name__ == "__main__":
    raise SystemExit(main())
